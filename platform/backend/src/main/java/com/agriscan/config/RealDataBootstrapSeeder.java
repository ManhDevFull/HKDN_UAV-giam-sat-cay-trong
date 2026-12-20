package com.agriscan.config;

import com.agriscan.dto.request.PlotRequest;
import com.agriscan.dto.request.SurveyRequest;
import com.agriscan.dto.response.PlotResponse;
import com.agriscan.dto.response.SurveyResponse;
import com.agriscan.entity.Survey;
import com.agriscan.repository.PlotRepository;
import com.agriscan.repository.SurveyRepository;
import com.agriscan.service.PlotService;
import com.agriscan.service.ProcessingResultService;
import com.agriscan.service.StorageService;
import com.agriscan.service.SurveyResultFileType;
import com.agriscan.service.SurveyService;
import com.fasterxml.jackson.databind.JsonNode;
import com.fasterxml.jackson.databind.ObjectMapper;
import lombok.RequiredArgsConstructor;
import lombok.extern.slf4j.Slf4j;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.boot.ApplicationArguments;
import org.springframework.boot.ApplicationRunner;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;
import org.springframework.stereotype.Component;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.io.InputStream;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.Paths;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.UUID;

/**
 * Automatically bootstraps the real Group A + Group B survey dataset into PostgreSQL/PostGIS
 * when starting against an empty database, and restores local web preview/GeoJSON storage files
 * if connecting to a shared cloud database whose DB rows already exist.
 */
@Slf4j
@Component
@RequiredArgsConstructor
@ConditionalOnProperty(name = "agriscan.seed.enabled", havingValue = "true", matchIfMissing = true)
public class RealDataBootstrapSeeder implements ApplicationRunner {

    private static final String LAGAI_UNION_POLYGON_JSON = """
            {
              "type": "Polygon",
              "coordinates": [[
                [108.2129051, 16.0769941],
                [108.2132755, 16.0769941],
                [108.2132755, 16.0772586],
                [108.2129051, 16.0772586],
                [108.2129051, 16.0769941]
              ]]
            }
            """;

    private static final List<SeedSurveySpec> SEED_SURVEYS = List.of(
            new SeedSurveySpec(
                    "bo2_lagai",
                    "survey_2026-12-18_lagai_bo2",
                    OffsetDateTime.parse("2026-12-18T09:00:00+07:00"),
                    OffsetDateTime.parse("2026-12-18T09:30:00+07:00"),
                    true
            ),
            new SeedSurveySpec(
                    "bo3_lagai",
                    "survey_2026-12-19_lagai_bo3",
                    OffsetDateTime.parse("2026-12-19T09:00:00+07:00"),
                    OffsetDateTime.parse("2026-12-19T09:30:00+07:00"),
                    true
            ),
            new SeedSurveySpec(
                    "bo4_saidat",
                    "survey_2026-12-19_saidat_bo4",
                    OffsetDateTime.parse("2026-12-19T10:30:00+07:00"),
                    OffsetDateTime.parse("2026-12-19T11:00:00+07:00"),
                    false
            )
    );

    private final PlotRepository plotRepository;
    private final SurveyRepository surveyRepository;
    private final PlotService plotService;
    private final SurveyService surveyService;
    private final ProcessingResultService processingResultService;
    private final StorageService storageService;
    private final ObjectMapper objectMapper;

    @Value("${agriscan.seed.dir:../seed-data}")
    private String seedDir;

    @Override
    public void run(ApplicationArguments args) {
        Path root = resolveSeedRoot();
        if (root == null) {
            log.info("Real data seed directory not found ({}); skipping bootstrap.", seedDir);
            return;
        }

        if (plotRepository.count() == 0) {
            seedEmptyDatabase(root);
        } else {
            ensureLocalStorageFiles(root);
        }
    }

    private Path resolveSeedRoot() {
        List<Path> candidates = List.of(
                Paths.get(seedDir),
                Paths.get("./seed-data"),
                Paths.get("../seed-data"),
                Paths.get("/app/seed-data")
        );
        for (Path candidate : candidates) {
            Path normalized = candidate.toAbsolutePath().normalize();
            if (Files.isDirectory(normalized.resolve("bo2_lagai"))) {
                return normalized;
            }
        }
        return null;
    }

    private void seedEmptyDatabase(Path root) {
        try {
            log.info("Database is empty — bootstrapping real Group A/B datasets from {}", root);

            JsonNode lagaiBoundary = objectMapper.readTree(LAGAI_UNION_POLYGON_JSON);
            PlotResponse plotLagai = plotService.createPlot(new PlotRequest(
                    "Vườn cây lá gai (dưới tán cây lớn)",
                    "Cây lá gai",
                    "Nhóm A & B (Đà Nẵng)",
                    lagaiBoundary,
                    null
            ));

            JsonNode saidatFeature = objectMapper.readTree(Files.readString(root.resolve("bo4_saidat/plot_boundary.geojson")));
            JsonNode saidatBoundary = saidatFeature.path("features").get(0).path("geometry");
            PlotResponse plotSaidat = plotService.createPlot(new PlotRequest(
                    "Vườn cây sài đất (ngoài trời nắng)",
                    "Cây sài đất",
                    "Nhóm A & B (Đà Nẵng)",
                    saidatBoundary,
                    null
            ));

            for (SeedSurveySpec spec : SEED_SURVEYS) {
                Path pkgDir = root.resolve(spec.folder());
                if (!Files.isDirectory(pkgDir)) {
                    continue;
                }
                UUID plotId = spec.useLagaiPlot() ? plotLagai.id() : plotSaidat.id();
                SurveyResponse created = surveyService.createSurvey(new SurveyRequest(
                        plotId,
                        spec.surveyCode(),
                        spec.startedAt(),
                        spec.endedAt(),
                        "drone",
                        "Nhóm A & Nhóm B",
                        "MAPIR Survey3W",
                        "RGN",
                        null,
                        null,
                        null
                ));

                ProcessingResultService.UploadPayload payload = new ProcessingResultService.UploadPayload(
                        null,
                        null,
                        null,
                        optionalFile(pkgDir.resolve("maps/ndvi_preview.png"), "image/png"),
                        optionalFile(pkgDir.resolve("maps/ortho_preview.png"), "image/png"),
                        optionalFile(pkgDir.resolve("maps/grid.geojson"), "application/geo+json"),
                        optionalFile(pkgDir.resolve("maps/statistics.json"), "application/json"),
                        optionalFile(pkgDir.resolve("alerts/alerts.geojson"), "application/geo+json"),
                        optionalFile(pkgDir.resolve("summary.json"), "application/json"),
                        true
                );

                processingResultService.importProcessingResults(created.id(), payload);
                log.info("Seeded survey '{}' from {}", spec.surveyCode(), spec.folder());
            }
        } catch (Exception ex) {
            log.error("Failed to bootstrap real Group A/B seed data", ex);
        }
    }

    private void ensureLocalStorageFiles(Path root) {
        for (SeedSurveySpec spec : SEED_SURVEYS) {
            surveyRepository.findWithPlotBySurveyCode(spec.surveyCode()).ifPresent(survey -> {
                UUID plotId = survey.getPlot().getId();
                UUID surveyId = survey.getId();
                Path pkgDir = root.resolve(spec.folder());
                if (!Files.isDirectory(pkgDir)) {
                    return;
                }
                restoreIfMissing(plotId, surveyId, SurveyResultFileType.ORTHO_PREVIEW, pkgDir.resolve("maps/ortho_preview.png"), "image/png");
                restoreIfMissing(plotId, surveyId, SurveyResultFileType.NDVI_PREVIEW, pkgDir.resolve("maps/ndvi_preview.png"), "image/png");
                restoreIfMissing(plotId, surveyId, SurveyResultFileType.GRID, pkgDir.resolve("maps/grid.geojson"), "application/geo+json");
                restoreIfMissing(plotId, surveyId, SurveyResultFileType.STATISTICS, pkgDir.resolve("maps/statistics.json"), "application/json");
                restoreIfMissing(plotId, surveyId, SurveyResultFileType.ALERTS, pkgDir.resolve("alerts/alerts.geojson"), "application/geo+json");
                restoreIfMissing(plotId, surveyId, SurveyResultFileType.PROCESSING_REPORT, pkgDir.resolve("summary.json"), "application/json");
            });
        }
    }

    private void restoreIfMissing(
            UUID plotId,
            UUID surveyId,
            SurveyResultFileType type,
            Path sourceFile,
            String contentType
    ) {
        if (!Files.isRegularFile(sourceFile)) {
            return;
        }
        if (storageService.findSurveyFilePath(plotId, surveyId, type).isPresent()) {
            return;
        }
        try {
            storageService.storeSurveyFile(plotId, surveyId, type, new PathMultipartFile(sourceFile, contentType));
            log.info("Restored local storage file {} for survey {}", type.getKey(), surveyId);
        } catch (Exception ex) {
            log.warn("Could not restore {} for survey {}: {}", type.getKey(), surveyId, ex.getMessage());
        }
    }

    private MultipartFile optionalFile(Path path, String contentType) {
        return Files.isRegularFile(path) ? new PathMultipartFile(path, contentType) : null;
    }

    private record SeedSurveySpec(
            String folder,
            String surveyCode,
            OffsetDateTime startedAt,
            OffsetDateTime endedAt,
            boolean useLagaiPlot
    ) {
    }

    private static final class PathMultipartFile implements MultipartFile {
        private final Path path;
        private final String contentType;

        private PathMultipartFile(Path path, String contentType) {
            this.path = path;
            this.contentType = contentType;
        }

        @Override
        public String getName() {
            return path.getFileName().toString();
        }

        @Override
        public String getOriginalFilename() {
            return path.getFileName().toString();
        }

        @Override
        public String getContentType() {
            return contentType;
        }

        @Override
        public boolean isEmpty() {
            return getSize() == 0;
        }

        @Override
        public long getSize() {
            try {
                return Files.size(path);
            } catch (IOException ex) {
                return 0;
            }
        }

        @Override
        public byte[] getBytes() throws IOException {
            return Files.readAllBytes(path);
        }

        @Override
        public InputStream getInputStream() throws IOException {
            return Files.newInputStream(path);
        }

        @Override
        public void transferTo(java.io.File dest) throws IOException {
            Files.copy(path, dest.toPath(), java.nio.file.StandardCopyOption.REPLACE_EXISTING);
        }
    }
}
