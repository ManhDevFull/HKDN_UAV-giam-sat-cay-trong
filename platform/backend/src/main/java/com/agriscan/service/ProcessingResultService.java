package com.agriscan.service;

import com.agriscan.dto.response.IndexValueSummaryResponse;
import com.agriscan.dto.response.ProcessingResultUploadResponse;
import com.agriscan.dto.response.SurveyResultsResponse;
import com.agriscan.entity.*;
import com.agriscan.exception.BadRequestException;
import com.agriscan.exception.ConflictException;
import com.agriscan.exception.ResourceNotFoundException;
import com.agriscan.mapper.GeoJsonMapper;
import com.agriscan.repository.AlertRepository;
import com.agriscan.repository.AnalysisUnitRepository;
import com.agriscan.repository.IndexValueRepository;
import com.agriscan.repository.SurveyRepository;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.persistence.EntityManager;
import lombok.RequiredArgsConstructor;
import org.locationtech.jts.geom.Envelope;
import org.locationtech.jts.geom.Geometry;
import org.locationtech.jts.geom.Point;
import org.locationtech.jts.geom.Polygon;
import org.springframework.core.io.Resource;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.OffsetDateTime;
import java.util.*;

@Service
@RequiredArgsConstructor
public class ProcessingResultService {

    private static final Set<String> VALID_ANOMALY_TYPES = Set.of("absolute", "spatial", "temporal");
    private static final Set<String> VALID_SEVERITIES = Set.of("low", "medium", "high");
    private static final Set<String> VALID_ALERT_STATUSES = Set.of("PENDING", "ASSIGNED", "INSPECTING", "VERIFIED", "DISMISSED");

    private final SurveyRepository surveyRepository;
    private final AnalysisUnitRepository analysisUnitRepository;
    private final IndexValueRepository indexValueRepository;
    private final AlertRepository alertRepository;
    private final StorageService storageService;
    private final GeoJsonMapper geoJsonMapper;
    private final TabularStatisticsParser tabularStatisticsParser;
    private final ObjectMapper objectMapper;
    private final EntityManager entityManager;

    public record UploadPayload(
            MultipartFile orthomosaic,
            MultipartFile ndvi,
            MultipartFile vegetationMask,
            MultipartFile ndviPreview,
            MultipartFile orthoPreview,
            MultipartFile grid,
            MultipartFile statistics,
            MultipartFile alerts,
            MultipartFile processingReport,
            boolean replace
    ) {
        public boolean hasAnyFile() {
            return isPresent(orthomosaic) || isPresent(ndvi) || isPresent(vegetationMask)
                    || isPresent(ndviPreview) || isPresent(orthoPreview)
                    || isPresent(grid) || isPresent(statistics)
                    || isPresent(alerts) || isPresent(processingReport);
        }

        private static boolean isPresent(MultipartFile file) {
            return file != null && !file.isEmpty();
        }
    }

    public record StoredFileDownload(
            Resource resource,
            String filename,
            String contentType
    ) {
    }

    private record ParsedUnit(
            String unitCode,
            Polygon geometry,
            Point centerPoint,
            Double areaM2
    ) {
    }

    private record ParsedStat(
            String unitCode,
            String indexName,
            Double meanValue,
            Double medianValue,
            Double stdValue,
            Double minValue,
            Double maxValue,
            Integer pixelCount,
            ParsedUnit embeddedUnit
    ) {
    }

    private record ParsedAlert(
            String alertCode,
            String sourceSurveyId,
            String unitCode,
            String anomalyType,
            String indexName,
            Double observedValue,
            Double referenceValue,
            String severity,
            Double priorityScore,
            Geometry geometry,
            String status,
            String reason
    ) {
    }

    @Transactional
    public ProcessingResultUploadResponse importProcessingResults(UUID surveyId, UploadPayload payload) {
        Survey survey = surveyRepository.findWithPlotById(surveyId)
                .orElseThrow(() -> new ResourceNotFoundException("Survey not found with id: " + surveyId));

        if (!payload.hasAnyFile()) {
            throw new BadRequestException("At least one processing result file must be uploaded");
        }

        boolean alreadyImported = "COMPLETED".equalsIgnoreCase(survey.getProcessingStatus())
                || indexValueRepository.existsBySurveyId(surveyId)
                || alertRepository.existsBySurveyId(surveyId);

        if (alreadyImported && !payload.replace()) {
            throw new ConflictException(
                    "Processing results already imported for survey " + survey.getSurveyCode()
                            + ". Pass replace=true to re-import.");
        }

        // 1. Validate magic bytes & file sizes of all uploaded parts BEFORE parsing or writing
        validateAllUploadedParts(payload);

        // 2. Parse and validate all structured inputs before mutating database or writing files
        List<String> warnings = new ArrayList<>();
        JsonNode reportNode = payload.processingReport() != null && !payload.processingReport().isEmpty()
                ? parseJsonFile(payload.processingReport(), "processingReport")
                : null;

        if (reportNode != null) {
            validateProcessingReport(reportNode, survey.getSurveyCode(), warnings);
        }

        List<ParsedUnit> parsedUnits = payload.grid() != null && !payload.grid().isEmpty()
                ? parseGridGeoJson(parseJsonFile(payload.grid(), "grid"))
                : List.of();

        List<ParsedStat> parsedStats = payload.statistics() != null && !payload.statistics().isEmpty()
                ? parseStatisticsFile(payload.statistics(), survey.getSurveyCode(), warnings)
                : List.of();

        List<ParsedAlert> parsedAlerts = payload.alerts() != null && !payload.alerts().isEmpty()
                ? parseAlertsGeoJson(parseJsonFile(payload.alerts(), "alerts"))
                : List.of();

        // 3. If replacing an existing import, remove previous survey-scoped index values and alerts first
        if (alreadyImported && payload.replace()) {
            alertRepository.deleteBySurveyId(surveyId);
            indexValueRepository.deleteBySurveyId(surveyId);
            entityManager.flush();
        }

        // 4. Upsert / reuse AnalysisUnits scoped to the plot and validate DB integrity BEFORE saving files
        UUID plotId = survey.getPlot().getId();
        Map<String, AnalysisUnit> unitCache = new LinkedHashMap<>();
        for (AnalysisUnit existing : analysisUnitRepository.findByPlotId(plotId)) {
            unitCache.put(existing.getUnitCode(), existing);
        }

        int unitsCreated = 0;
        int unitsReused = 0;
        Set<String> touchedUnitCodes = new HashSet<>();

        for (ParsedUnit unit : parsedUnits) {
            AnalysisUnit resolved = unitCache.get(unit.unitCode());
            if (resolved == null) {
                resolved = saveNewAnalysisUnit(survey.getPlot(), unit);
                unitCache.put(unit.unitCode(), resolved);
                unitsCreated++;
            } else if (touchedUnitCodes.add(unit.unitCode())) {
                unitsReused++;
            }
        }

        // 5. Save IndexValues (and create missing units from statistics geometry_wgs84 if grid was omitted)
        List<IndexValue> indexEntities = new ArrayList<>();
        Set<String> seenIndexKeys = new HashSet<>();
        for (ParsedStat stat : parsedStats) {
            AnalysisUnit unit = unitCache.get(stat.unitCode());
            if (unit == null) {
                if (stat.embeddedUnit() != null) {
                    unit = saveNewAnalysisUnit(survey.getPlot(), stat.embeddedUnit());
                    unitCache.put(stat.unitCode(), unit);
                    unitsCreated++;
                } else {
                    throw new BadRequestException("Statistics references unknown analysis unit: " + stat.unitCode()
                            + ". Upload grid.geojson or include geometry_wgs84 in statistics.json.");
                }
            } else if (touchedUnitCodes.add(stat.unitCode())) {
                unitsReused++;
            }

            String dedupKey = stat.unitCode() + "::" + stat.indexName();
            if (!seenIndexKeys.add(dedupKey)) {
                throw new BadRequestException("Duplicate index record in statistics for unit '"
                        + stat.unitCode() + "' and index '" + stat.indexName() + "'");
            }

            indexEntities.add(IndexValue.builder()
                    .survey(survey)
                    .unit(unit)
                    .indexName(stat.indexName())
                    .meanValue(stat.meanValue())
                    .medianValue(stat.medianValue())
                    .stdValue(stat.stdValue())
                    .minValue(stat.minValue())
                    .maxValue(stat.maxValue())
                    .pixelCount(stat.pixelCount())
                    .build());
        }
        if (!indexEntities.isEmpty()) {
            indexValueRepository.saveAll(indexEntities);
        }

        // 6. Save Alerts
        List<Alert> alertEntities = new ArrayList<>();
        Set<String> seenAlertCodes = new HashSet<>();
        for (ParsedAlert parsedAlert : parsedAlerts) {
            if (!seenAlertCodes.add(parsedAlert.alertCode())) {
                throw new BadRequestException("Duplicate alert_code in alerts.geojson: " + parsedAlert.alertCode());
            }
            String effectiveAlertCode = resolveEffectiveAlertCode(parsedAlert, survey, warnings);

            AnalysisUnit unit = unitCache.get(parsedAlert.unitCode());
            if (unit == null) {
                throw new BadRequestException("Alert '" + parsedAlert.alertCode()
                        + "' references unknown analysis unit: " + parsedAlert.unitCode()
                        + ". Upload grid.geojson or statistics.json containing unit definitions.");
            }

            alertEntities.add(Alert.builder()
                    .survey(survey)
                    .unit(unit)
                    .alertCode(effectiveAlertCode)
                    .anomalyType(parsedAlert.anomalyType())
                    .indexName(parsedAlert.indexName())
                    .observedValue(parsedAlert.observedValue())
                    .referenceValue(parsedAlert.referenceValue())
                    .severity(parsedAlert.severity())
                    .priorityScore(parsedAlert.priorityScore())
                    .geometry(parsedAlert.geometry())
                    .status(parsedAlert.status())
                    .reason(parsedAlert.reason())
                    .build());
        }
        if (!alertEntities.isEmpty()) {
            alertRepository.saveAll(alertEntities);
        }

        // 7. Persist validated files to server-managed storage directory after DB persistence succeeds
        List<String> storedFiles = new ArrayList<>();

        String orthoPreviewPath = null;
        Optional<String> orthoPath = storeIfPresent(plotId, surveyId, SurveyResultFileType.ORTHOMOSAIC, payload.orthomosaic(), storedFiles);
        if (payload.orthoPreview() != null && !payload.orthoPreview().isEmpty()) {
            orthoPreviewPath = storeIfPresent(plotId, surveyId, SurveyResultFileType.ORTHO_PREVIEW, payload.orthoPreview(), storedFiles)
                    .orElse(null);
        } else if (orthoPath.isPresent()) {
            // Derive ortho-preview from orthomosaic when no dedicated preview uploaded:
            // browser-renderable orthomosaics (png/jpg/webp) serve as their own preview;
            // .tif orthomosaics remain raw-only and get no server-side raster conversion.
            String orthoName = storageService.findSurveyFilePath(plotId, surveyId, SurveyResultFileType.ORTHOMOSAIC)
                    .map(p -> p.getFileName().toString())
                    .filter(n -> n.endsWith(".png") || n.endsWith(".jpg") || n.endsWith(".jpeg") || n.endsWith(".webp"))
                    .orElse(null);
            if (orthoName != null) {
                orthoPreviewPath = orthoPath.get();
            }
        }
        survey.setOrthomosaicPath(orthoPath.orElse(survey.getOrthomosaicPath()));
        survey.setOrthoPreviewPath(orthoPreviewPath);

        storeIfPresent(plotId, surveyId, SurveyResultFileType.NDVI, payload.ndvi(), storedFiles)
                .ifPresent(survey::setNdviPath);
        storeIfPresent(plotId, surveyId, SurveyResultFileType.VEGETATION_MASK, payload.vegetationMask(), storedFiles);
        storeIfPresent(plotId, surveyId, SurveyResultFileType.NDVI_PREVIEW, payload.ndviPreview(), storedFiles);
        storeIfPresent(plotId, surveyId, SurveyResultFileType.GRID, payload.grid(), storedFiles);
        storeIfPresent(plotId, surveyId, SurveyResultFileType.STATISTICS, payload.statistics(), storedFiles);
        storeIfPresent(plotId, surveyId, SurveyResultFileType.ALERTS, payload.alerts(), storedFiles);
        storeIfPresent(plotId, surveyId, SurveyResultFileType.PROCESSING_REPORT, payload.processingReport(), storedFiles)
                .ifPresent(survey::setMetadataPath);

        // 8. Mark Survey COMPLETED
        survey.setProcessingStatus("COMPLETED");
        surveyRepository.save(survey);

        return new ProcessingResultUploadResponse(
                survey.getId(),
                survey.getSurveyCode(),
                survey.getProcessingStatus(),
                alreadyImported && payload.replace(),
                storedFiles.size(),
                unitsCreated,
                unitsReused,
                indexEntities.size(),
                alertEntities.size(),
                storedFiles,
                warnings,
                OffsetDateTime.now()
        );
    }

    @Transactional(readOnly = true)
    public SurveyResultsResponse getSurveyResults(UUID surveyId) {
        Survey survey = surveyRepository.findWithPlotById(surveyId)
                .orElseThrow(() -> new ResourceNotFoundException("Survey not found with id: " + surveyId));

        UUID plotId = survey.getPlot().getId();
        List<IndexValue> indexValues = indexValueRepository.findBySurveyId(surveyId);
        long alertCount = alertRepository.countBySurveyId(surveyId);
        long unitCount = indexValues.stream()
                .map(iv -> iv.getUnit().getId())
                .distinct()
                .count();

        JsonNode reportNode = storageService.readSurveyFileAsString(plotId, surveyId, SurveyResultFileType.PROCESSING_REPORT)
                .map(raw -> {
                    try {
                        return objectMapper.readTree(raw);
                    } catch (IOException ex) {
                        return null;
                    }
                })
                .orElse(null);

        String orthomosaicDownloadUrl = resolveDownloadUrl(plotId, surveyId, SurveyResultFileType.ORTHOMOSAIC, survey.getOrthomosaicPath());
        String ndviDownloadUrl = resolveDownloadUrl(plotId, surveyId, SurveyResultFileType.NDVI, survey.getNdviPath());
        String ndviPreviewUrl = resolveDownloadUrl(plotId, surveyId, SurveyResultFileType.NDVI_PREVIEW, null);
        String orthoPreviewUrl = resolveDownloadUrl(plotId, surveyId, SurveyResultFileType.ORTHO_PREVIEW, survey.getOrthoPreviewPath());

        // Only expose browser-renderable image/tile URLs as orthomosaicUrl for Leaflet ImageOverlay/TileLayer
        // Priority: ortho-preview (browser-renderable) > orthomosaic (if browser-renderable) > null
        String browserRenderableOrthoUrl = resolveBrowserRenderableOrthoUrl(plotId, surveyId, survey.getOrthomosaicPath(), orthoPreviewUrl);
        Boolean syntheticDemo = isSyntheticDemoReport(reportNode);
        List<List<Double>> orthomosaicBounds = computeOrthomosaicBounds(plotId, surveyId, indexValues);

        List<IndexValueSummaryResponse> summaries = indexValues.stream()
                .map(iv -> {
                    AnalysisUnit unit = iv.getUnit();
                    Point center = unit != null ? unit.getCenterPoint() : null;
                    // JTS Point.getY() = latitude (Vĩ độ), getX() = longitude (Kinh độ), SRID 4326.
                    return new IndexValueSummaryResponse(
                            iv.getId(),
                            unit != null ? unit.getUnitCode() : null,
                            iv.getIndexName(),
                            iv.getMeanValue(),
                            iv.getMedianValue(),
                            iv.getStdValue(),
                            iv.getMinValue(),
                            iv.getMaxValue(),
                            iv.getPixelCount(),
                            center != null ? center.getY() : null,
                            center != null ? center.getX() : null
                    );
                })
                .toList();

        return new SurveyResultsResponse(
                survey.getId(),
                plotId,
                survey.getPlot().getName(),
                survey.getSurveyCode(),
                survey.getProcessingStatus(),
                survey.getStartedAt(),
                survey.getEndedAt(),
                survey.getOperator(),
                survey.getCameraFilter(),
                syntheticDemo,
                orthomosaicBounds,
                browserRenderableOrthoUrl,
                ndviPreviewUrl,
                orthoPreviewUrl,
                orthomosaicDownloadUrl,
                ndviDownloadUrl,
                resolveDownloadUrl(plotId, surveyId, SurveyResultFileType.VEGETATION_MASK, null),
                resolveDownloadUrl(plotId, surveyId, SurveyResultFileType.GRID, null),
                resolveDownloadUrl(plotId, surveyId, SurveyResultFileType.STATISTICS, null),
                resolveDownloadUrl(plotId, surveyId, SurveyResultFileType.ALERTS, null),
                resolveDownloadUrl(plotId, surveyId, SurveyResultFileType.PROCESSING_REPORT, survey.getMetadataPath()),
                reportNode,
                unitCount,
                alertCount,
                summaries
        );
    }

    @Transactional(readOnly = true)
    public StoredFileDownload loadSurveyFile(UUID surveyId, String fileKey) {
        Survey survey = surveyRepository.findWithPlotById(surveyId)
                .orElseThrow(() -> new ResourceNotFoundException("Survey not found with id: " + surveyId));

        SurveyResultFileType fileType = SurveyResultFileType.fromKey(fileKey);
        UUID plotId = survey.getPlot().getId();
        Path filePath = storageService.findSurveyFilePath(plotId, surveyId, fileType)
                .orElseThrow(() -> new ResourceNotFoundException(
                        "File '" + fileType.getKey() + "' not found for survey: " + surveyId));

        Resource resource = storageService.loadSurveyFileAsResource(plotId, surveyId, fileType);
        String mediaType = storageService.detectMediaType(filePath, fileType);
        return new StoredFileDownload(resource, filePath.getFileName().toString(), mediaType);
    }

    private void validateAllUploadedParts(UploadPayload payload) {
        validatePart(SurveyResultFileType.ORTHOMOSAIC, payload.orthomosaic());
        validatePart(SurveyResultFileType.NDVI, payload.ndvi());
        validatePart(SurveyResultFileType.VEGETATION_MASK, payload.vegetationMask());
        validatePart(SurveyResultFileType.NDVI_PREVIEW, payload.ndviPreview());
        validatePart(SurveyResultFileType.GRID, payload.grid());
        validatePart(SurveyResultFileType.STATISTICS, payload.statistics());
        validatePart(SurveyResultFileType.ALERTS, payload.alerts());
        validatePart(SurveyResultFileType.PROCESSING_REPORT, payload.processingReport());
    }

    private void validatePart(SurveyResultFileType type, MultipartFile file) {
        if (file == null || file.isEmpty()) {
            return;
        }
        String ext = extractExtension(file.getOriginalFilename(), type);
        storageService.validateFileSizeAndMagic(file, ext, type.getKey());
    }

    private String extractExtension(String originalFilename, SurveyResultFileType type) {
        if (originalFilename == null || originalFilename.isBlank()) {
            return type.defaultExtension();
        }
        String sanitized = Paths.get(originalFilename).getFileName().toString().trim();
        int dotIndex = sanitized.lastIndexOf('.');
        if (dotIndex < 0) {
            throw new BadRequestException("File '" + type.getKey() + "' must have a valid extension: "
                    + type.getAllowedExtensions());
        }
        String ext = sanitized.substring(dotIndex).toLowerCase(Locale.ROOT);
        if (!type.getAllowedExtensions().contains(ext)) {
            throw new BadRequestException("Unsupported file extension '" + ext + "' for '" + type.getKey()
                    + "'. Allowed: " + type.getAllowedExtensions());
        }
        return ext;
    }

    private Optional<String> storeIfPresent(
            UUID plotId,
            UUID surveyId,
            SurveyResultFileType type,
            MultipartFile file,
            List<String> storedFiles
    ) {
        if (file == null || file.isEmpty()) {
            return Optional.empty();
        }
        String relativePath = storageService.storeSurveyFile(plotId, surveyId, type, file);
        storedFiles.add("/api/surveys/" + surveyId + "/files/" + type.getKey());
        return Optional.of(relativePath);
    }

    private String resolveDownloadUrl(UUID plotId, UUID surveyId, SurveyResultFileType fileType, String fallbackPath) {
        if (storageService.findSurveyFilePath(plotId, surveyId, fileType).isPresent()) {
            return "/api/surveys/" + surveyId + "/files/" + fileType.getKey();
        }
        if (fallbackPath != null && (fallbackPath.startsWith("http://") || fallbackPath.startsWith("https://")
                || fallbackPath.startsWith("/api/") || fallbackPath.startsWith("/storage/"))) {
            return fallbackPath;
        }
        return null;
    }

    private String resolveBrowserRenderableOrthoUrl(UUID plotId, UUID surveyId, String orthomosaicPath, String orthoPreviewUrl) {
        // Priority 1: dedicated ortho-preview (always browser-renderable png/jpg/webp)
        if (orthoPreviewUrl != null) {
            return orthoPreviewUrl;
        }
        // Priority 2: orthomosaic stored file if it is browser-renderable
        Optional<Path> storedOrtho = storageService.findSurveyFilePath(plotId, surveyId, SurveyResultFileType.ORTHOMOSAIC);
        if (storedOrtho.isPresent()) {
            String name = storedOrtho.get().getFileName().toString().toLowerCase(Locale.ROOT);
            if (name.endsWith(".png") || name.endsWith(".jpg") || name.endsWith(".jpeg") || name.endsWith(".webp")) {
                return "/api/surveys/" + surveyId + "/files/orthomosaic";
            }
        }
        // Priority 3: fallback external/API/path URL for orthomosaic
        if (orthomosaicPath != null) {
            String lower = orthomosaicPath.toLowerCase(Locale.ROOT);
            boolean isExternalOrTile = orthomosaicPath.contains("{z}")
                    || lower.endsWith(".png") || lower.endsWith(".jpg") || lower.endsWith(".jpeg") || lower.endsWith(".webp");
            if (isExternalOrTile && (orthomosaicPath.startsWith("http://") || orthomosaicPath.startsWith("https://")
                    || orthomosaicPath.startsWith("/api/") || orthomosaicPath.startsWith("/storage/"))) {
                return orthomosaicPath;
            }
        }
        return null;
    }

    private String resolveEffectiveAlertCode(ParsedAlert parsedAlert, Survey survey, List<String> warnings) {
        String code = parsedAlert.alertCode();
        if (!alertRepository.existsByAlertCode(code)) {
            return code;
        }
        String srcSurveyId = parsedAlert.sourceSurveyId();
        boolean isReusedForeignPackage = srcSurveyId != null && !srcSurveyId.equals(survey.getSurveyCode());
        if (isReusedForeignPackage && survey.getId() != null) {
            String suffix = "-" + survey.getId().toString().substring(0, 8).toUpperCase(Locale.ROOT);
            int maxBaseLen = 100 - suffix.length();
            String scoped = (code.length() > maxBaseLen ? code.substring(0, maxBaseLen) : code) + suffix;
            if (!alertRepository.existsByAlertCode(scoped)) {
                warnings.add("Scoped reused alert_code '" + code + "' to '" + scoped
                        + "' because package survey_id '" + srcSurveyId + "' was already imported elsewhere");
                return scoped;
            }
        }
        throw new ConflictException("Alert code already exists in database: " + code);
    }

    private Boolean isSyntheticDemoReport(JsonNode reportNode) {
        if (reportNode == null || !reportNode.isObject()) {
            return false;
        }
        if (reportNode.path("analysis_eligibility").path("synthetic").asBoolean(false)) {
            return true;
        }
        return "demo".equalsIgnoreCase(reportNode.path("mode").asText());
    }

    private List<List<Double>> computeOrthomosaicBounds(UUID plotId, UUID surveyId, List<IndexValue> indexValues) {
        Envelope envelope = new Envelope();
        for (IndexValue iv : indexValues) {
            Polygon geom = iv.getUnit().getGeometry();
            if (geom != null && !geom.isEmpty()) {
                envelope.expandToInclude(geom.getEnvelopeInternal());
            }
        }
        if (envelope.isNull()) {
            storageService.readSurveyFileAsString(plotId, surveyId, SurveyResultFileType.GRID)
                    .ifPresent(raw -> expandEnvelopeFromGeoJson(raw, envelope));
        }
        if (envelope.isNull()) {
            return null;
        }
        return List.of(
                List.of(envelope.getMinY(), envelope.getMinX()),
                List.of(envelope.getMaxY(), envelope.getMaxX())
        );
    }

    private void expandEnvelopeFromGeoJson(String rawGeoJson, Envelope envelope) {
        try {
            JsonNode root = objectMapper.readTree(rawGeoJson);
            JsonNode features = root.path("features");
            if (!features.isArray()) {
                return;
            }
            for (JsonNode feature : features) {
                Geometry geom = geoJsonMapper.toGeometry(feature.get("geometry"));
                if (geom != null && !geom.isEmpty()) {
                    envelope.expandToInclude(geom.getEnvelopeInternal());
                }
            }
        } catch (Exception ignored) {
            // Keep envelope unchanged if fallback file cannot be parsed
        }
    }

    private AnalysisUnit saveNewAnalysisUnit(Plot plot, ParsedUnit unit) {
        AnalysisUnit entity = AnalysisUnit.builder()
                .plot(plot)
                .unitCode(unit.unitCode())
                .geometry(unit.geometry())
                .centerPoint(unit.centerPoint())
                .areaM2(unit.areaM2())
                .build();
        return analysisUnitRepository.save(entity);
    }

    private JsonNode parseJsonFile(MultipartFile file, String fieldName) {
        try {
            return objectMapper.readTree(file.getInputStream());
        } catch (IOException ex) {
            throw new BadRequestException("Invalid JSON in '" + fieldName + "': " + ex.getMessage());
        }
    }

    private void validateProcessingReport(JsonNode reportNode, String surveyCode, List<String> warnings) {
        if (!reportNode.isObject()) {
            throw new BadRequestException("processingReport must be a JSON object");
        }
        String reportStatus = textOrNull(reportNode.get("status"));
        if ("failed".equalsIgnoreCase(reportStatus)) {
            throw new BadRequestException("Cannot import processing results with status='failed'");
        }
        String reportSurveyId = textOrNull(reportNode.get("survey_id"));
        if (reportSurveyId != null && !reportSurveyId.equals(surveyCode)) {
            warnings.add("processingReport survey_id '" + reportSurveyId
                    + "' differs from target surveyCode '" + surveyCode + "'");
        }
        JsonNode warningsNode = reportNode.get("warnings");
        if (warningsNode != null && warningsNode.isArray()) {
            for (JsonNode w : warningsNode) {
                if (w.isTextual() && !w.asText().isBlank()) {
                    warnings.add(w.asText());
                }
            }
        }
    }

    private List<ParsedUnit> parseGridGeoJson(JsonNode root) {
        if (!"FeatureCollection".equalsIgnoreCase(root.path("type").asText())) {
            throw new BadRequestException("grid GeoJSON must be a FeatureCollection");
        }
        JsonNode features = root.path("features");
        if (!features.isArray()) {
            throw new BadRequestException("grid GeoJSON must contain a 'features' array");
        }
        List<ParsedUnit> units = new ArrayList<>(features.size());
        for (int i = 0; i < features.size(); i++) {
            JsonNode feature = features.get(i);
            JsonNode props = feature.path("properties");
            String unitCode = firstNonBlank(
                    textOrNull(props.get("unit_code")),
                    textOrNull(props.get("unit_id")),
                    textOrNull(feature.get("id"))
            );
            if (unitCode == null) {
                throw new BadRequestException("grid feature #" + i + " is missing properties.unit_code");
            }
            Polygon polygon = geoJsonMapper.toPolygon(feature.get("geometry"));
            Point center = props.hasNonNull("center_point")
                    ? geoJsonMapper.toPoint(props.get("center_point"))
                    : createCentroidPoint(polygon);
            Double areaM2 = finiteDoubleOrNull(props.get("area_m2"));
            if (areaM2 == null) {
                areaM2 = geoJsonMapper.approximateAreaM2(polygon);
            }
            units.add(new ParsedUnit(unitCode, polygon, center, areaM2));
        }
        return units;
    }

    private List<ParsedStat> parseStatisticsFile(MultipartFile file, String surveyCode, List<String> warnings) {
        String filename = file.getOriginalFilename() != null
                ? file.getOriginalFilename().toLowerCase(Locale.ROOT)
                : "";
        if (filename.endsWith(".csv") || filename.endsWith(".xlsx")) {
            String ext = filename.endsWith(".xlsx") ? ".xlsx" : ".csv";
            return tabularStatisticsParser.parse(file, ext).stream()
                    .map(row -> new ParsedStat(
                            row.unitCode(),
                            row.indexName(),
                            row.meanValue(),
                            row.medianValue(),
                            row.stdValue(),
                            row.minValue(),
                            row.maxValue(),
                            row.pixelCount(),
                            null
                    ))
                    .toList();
        }
        JsonNode root = parseJsonFile(file, "statistics");
        JsonNode recordsNode;
        if (root.isArray()) {
            recordsNode = root;
        } else if (root.isObject() && root.path("records").isArray()) {
            recordsNode = root.path("records");
            String statsSurveyId = textOrNull(root.get("survey_id"));
            if (statsSurveyId != null && !statsSurveyId.equals(surveyCode)) {
                warnings.add("statistics survey_id '" + statsSurveyId
                        + "' differs from target surveyCode '" + surveyCode + "'");
            }
        } else {
            throw new BadRequestException("statistics JSON must be an array or an object with a 'records' array");
        }

        List<ParsedStat> stats = new ArrayList<>(recordsNode.size());
        for (int i = 0; i < recordsNode.size(); i++) {
            JsonNode row = recordsNode.get(i);
            String unitCode = firstNonBlank(
                    textOrNull(row.get("unit_code")),
                    textOrNull(row.get("unit_id"))
            );
            if (unitCode == null) {
                throw new BadRequestException("statistics record #" + i + " is missing unit_code");
            }
            String indexName = firstNonBlank(textOrNull(row.get("index_name")), "NDVI").toUpperCase(Locale.ROOT);
            Double mean = firstFiniteDouble(row.get("mean_value"), row.get("mean_ndvi"));
            Double median = firstFiniteDouble(row.get("median_value"), row.get("median_ndvi"));
            Double std = firstFiniteDouble(row.get("std_value"), row.get("std_ndvi"));
            Double min = firstFiniteDouble(row.get("min_value"), row.get("min_ndvi"));
            Double max = firstFiniteDouble(row.get("max_value"), row.get("max_ndvi"));
            Integer pixelCount = firstInteger(row.get("pixel_count"), row.get("vegetation_pixel_count"));

            ParsedUnit embeddedUnit = null;
            if (row.hasNonNull("geometry_wgs84")) {
                Polygon poly = geoJsonMapper.toPolygon(row.get("geometry_wgs84"));
                Point center = row.hasNonNull("center_point")
                        ? geoJsonMapper.toPoint(row.get("center_point"))
                        : createCentroidPoint(poly);
                Double areaM2 = finiteDoubleOrNull(row.get("area_m2"));
                if (areaM2 == null) {
                    areaM2 = geoJsonMapper.approximateAreaM2(poly);
                }
                embeddedUnit = new ParsedUnit(unitCode, poly, center, areaM2);
            }

            stats.add(new ParsedStat(unitCode, indexName, mean, median, std, min, max, pixelCount, embeddedUnit));
        }
        return stats;
    }

    private List<ParsedAlert> parseAlertsGeoJson(JsonNode root) {
        if (!"FeatureCollection".equalsIgnoreCase(root.path("type").asText())) {
            throw new BadRequestException("alerts GeoJSON must be a FeatureCollection");
        }
        JsonNode features = root.path("features");
        if (!features.isArray()) {
            throw new BadRequestException("alerts GeoJSON must contain a 'features' array");
        }

        List<ParsedAlert> alerts = new ArrayList<>(features.size());
        for (int i = 0; i < features.size(); i++) {
            JsonNode feature = features.get(i);
            JsonNode props = feature.path("properties");

            String alertCode = textOrNull(props.get("alert_code"));
            if (alertCode == null) {
                throw new BadRequestException("alert feature #" + i + " is missing properties.alert_code");
            }

            String firstUnitFromList = null;
            JsonNode unitIdsNode = props.get("unit_ids");
            if (unitIdsNode != null && unitIdsNode.isArray() && !unitIdsNode.isEmpty()) {
                firstUnitFromList = textOrNull(unitIdsNode.get(0));
            }
            String unitCode = firstNonBlank(
                    textOrNull(props.get("unit_code")),
                    textOrNull(props.get("unit_id")),
                    firstUnitFromList
            );
            if (unitCode == null) {
                throw new BadRequestException("alert '" + alertCode + "' is missing unit_code/unit_id");
            }

            String anomalyType = textOrNull(props.get("anomaly_type"));
            if (anomalyType != null) {
                anomalyType = anomalyType.toLowerCase(Locale.ROOT);
                if (!VALID_ANOMALY_TYPES.contains(anomalyType)) {
                    throw new BadRequestException("Invalid anomaly_type '" + anomalyType + "' for alert " + alertCode);
                }
            }

            String indexName = firstNonBlank(textOrNull(props.get("index_name")), "NDVI").toUpperCase(Locale.ROOT);

            Double observedValue = finiteDoubleOrNull(props.get("observed_value"));
            if (observedValue == null) {
                throw new BadRequestException("alert '" + alertCode + "' is missing numeric observed_value");
            }
            Double referenceValue = finiteDoubleOrNull(props.get("reference_value"));

            String severity = textOrNull(props.get("severity"));
            if (severity != null) {
                severity = severity.toLowerCase(Locale.ROOT);
                if (!VALID_SEVERITIES.contains(severity)) {
                    throw new BadRequestException("Invalid severity '" + severity + "' for alert " + alertCode);
                }
            }

            Double priorityScore = finiteDoubleOrNull(props.get("priority_score"));
            if (priorityScore == null) {
                throw new BadRequestException("alert '" + alertCode + "' is missing numeric priority_score");
            }

            String status = firstNonBlank(textOrNull(props.get("status")), "PENDING").toUpperCase(Locale.ROOT);
            if (!VALID_ALERT_STATUSES.contains(status)) {
                throw new BadRequestException("Invalid alert status '" + status + "' for alert " + alertCode);
            }

            Geometry geometry = geoJsonMapper.toGeometry(feature.get("geometry"));
            String reason = textOrNull(props.get("reason"));
            String sourceSurveyId = textOrNull(props.get("survey_id"));

            alerts.add(new ParsedAlert(
                    alertCode,
                    sourceSurveyId,
                    unitCode,
                    anomalyType,
                    indexName,
                    observedValue,
                    referenceValue,
                    severity,
                    priorityScore,
                    geometry,
                    status,
                    reason
            ));
        }
        return alerts;
    }

    private Point createCentroidPoint(Polygon polygon) {
        Point centroid = polygon.getCentroid();
        centroid.setSRID(GeoJsonMapper.SRID_WGS84);
        return centroid;
    }

    private String textOrNull(JsonNode node) {
        if (node == null || node.isNull()) return null;
        String text = node.asText();
        return text == null || text.isBlank() ? null : text.trim();
    }

    private String firstNonBlank(String... values) {
        for (String v : values) {
            if (v != null && !v.isBlank()) {
                return v.trim();
            }
        }
        return null;
    }

    private Double finiteDoubleOrNull(JsonNode node) {
        if (node == null || node.isNull() || !node.isNumber()) return null;
        double value = node.asDouble();
        return Double.isFinite(value) ? value : null;
    }

    private Double firstFiniteDouble(JsonNode primary, JsonNode fallback) {
        Double first = finiteDoubleOrNull(primary);
        return first != null ? first : finiteDoubleOrNull(fallback);
    }

    private Integer firstInteger(JsonNode primary, JsonNode fallback) {
        if (primary != null && primary.isIntegralNumber()) return primary.asInt();
        if (fallback != null && fallback.isIntegralNumber()) return fallback.asInt();
        return null;
    }
}
