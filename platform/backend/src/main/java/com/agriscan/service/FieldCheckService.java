package com.agriscan.service;

import com.agriscan.dto.request.FieldCheckRequest;
import com.agriscan.dto.response.FieldCheckResponse;
import com.agriscan.entity.Alert;
import com.agriscan.entity.FieldCheck;
import com.agriscan.exception.BadRequestException;
import com.agriscan.exception.ResourceNotFoundException;
import com.agriscan.mapper.GeoJsonMapper;
import com.agriscan.repository.AlertRepository;
import com.agriscan.repository.FieldCheckRepository;
import lombok.RequiredArgsConstructor;
import org.locationtech.jts.geom.Coordinate;
import org.locationtech.jts.geom.GeometryFactory;
import org.locationtech.jts.geom.Point;
import org.locationtech.jts.geom.PrecisionModel;
import org.springframework.core.io.Resource;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;
import org.springframework.web.multipart.MultipartFile;

import java.time.OffsetDateTime;
import java.util.Locale;
import java.util.Set;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class FieldCheckService {

    public static final Set<String> VALID_CONCLUSIONS = Set.of(
            "NORMAL",
            "WATER_STRESS",
            "NUTRIENT_STRESS",
            "PEST_OR_DISEASE_SUSPECTED",
            "OTHER"
    );

    private static final GeometryFactory GEOMETRY_FACTORY =
            new GeometryFactory(new PrecisionModel(), GeoJsonMapper.SRID_WGS84);

    private final FieldCheckRepository fieldCheckRepository;
    private final AlertRepository alertRepository;
    private final StorageService storageService;

    @Transactional(readOnly = true)
    public Page<FieldCheckResponse> listFieldChecks(
            UUID alertId,
            UUID surveyId,
            UUID plotId,
            String conclusion,
            Pageable pageable
    ) {
        String normalizedConclusion = normalizeConclusionFilter(conclusion);
        return fieldCheckRepository.findFiltered(alertId, surveyId, plotId, normalizedConclusion, pageable)
                .map(this::toResponse);
    }

    @Transactional(readOnly = true)
    public FieldCheckResponse getFieldCheckById(UUID id) {
        FieldCheck fieldCheck = fieldCheckRepository.findWithDetailsById(id)
                .orElseThrow(() -> new ResourceNotFoundException("FieldCheck not found with id: " + id));
        return toResponse(fieldCheck);
    }

    @Transactional
    public FieldCheckResponse createFieldCheck(FieldCheckRequest request, MultipartFile imageFile) {
        Alert alert = alertRepository.findWithDetailsById(request.alertId())
                .orElseThrow(() -> new ResourceNotFoundException("Alert not found with id: " + request.alertId()));

        String conclusion = normalizeRequiredConclusion(request.conclusion());
        Point location = buildOptionalPoint(request.latitude(), request.longitude());

        String imagePath = null;
        if (imageFile != null && !imageFile.isEmpty()) {
            imagePath = storageService.storeFieldCheckImage(alert.getId(), imageFile);
        }

        FieldCheck fieldCheck = FieldCheck.builder()
                .alert(alert)
                .inspector(request.inspector().trim())
                .checkedAt(request.checkedAt() != null ? request.checkedAt() : OffsetDateTime.now())
                .conclusion(conclusion)
                .notes(request.notes() != null ? request.notes().trim() : null)
                .imagePath(imagePath)
                .location(location)
                .build();

        FieldCheck saved = fieldCheckRepository.save(fieldCheck);

        if (request.shouldMarkAlertVerified()) {
            alert.setStatus("VERIFIED");
            alertRepository.save(alert);
        } else if ("PENDING".equals(alert.getStatus()) || "ASSIGNED".equals(alert.getStatus())) {
            alert.setStatus("INSPECTING");
            alertRepository.save(alert);
        }

        return toResponse(saved);
    }

    @Transactional(readOnly = true)
    public FieldCheckImage loadImage(UUID id) {
        FieldCheck fieldCheck = fieldCheckRepository.findById(id)
                .orElseThrow(() -> new ResourceNotFoundException("FieldCheck not found with id: " + id));
        if (fieldCheck.getImagePath() == null || fieldCheck.getImagePath().isBlank()) {
            throw new ResourceNotFoundException("No image attached to field check: " + id);
        }
        Resource resource = storageService.loadRelativeFileAsResource(fieldCheck.getImagePath());
        String mediaType = storageService.detectImageMediaType(fieldCheck.getImagePath());
        return new FieldCheckImage(resource, mediaType);
    }

    private String normalizeConclusionFilter(String conclusion) {
        if (conclusion == null || conclusion.isBlank()) {
            return null;
        }
        return normalizeRequiredConclusion(conclusion);
    }

    private String normalizeRequiredConclusion(String conclusion) {
        if (conclusion == null || conclusion.isBlank()) {
            throw new BadRequestException("Conclusion is required. Allowed: " + VALID_CONCLUSIONS);
        }
        String upper = conclusion.trim().toUpperCase(Locale.ROOT);
        if (!VALID_CONCLUSIONS.contains(upper)) {
            throw new BadRequestException("Invalid conclusion '" + conclusion + "'. Allowed: " + VALID_CONCLUSIONS);
        }
        return upper;
    }

    private Point buildOptionalPoint(Double latitude, Double longitude) {
        if (latitude == null && longitude == null) {
            return null;
        }
        if (latitude == null || longitude == null) {
            throw new BadRequestException("Both latitude and longitude must be provided together");
        }
        if (!Double.isFinite(latitude) || !Double.isFinite(longitude)
                || latitude < -90.0 || latitude > 90.0
                || longitude < -180.0 || longitude > 180.0) {
            throw new BadRequestException("Invalid GPS coordinates. Latitude must be in [-90, 90], longitude in [-180, 180]");
        }
        Point point = GEOMETRY_FACTORY.createPoint(new Coordinate(longitude, latitude));
        point.setSRID(GeoJsonMapper.SRID_WGS84);
        return point;
    }

    private FieldCheckResponse toResponse(FieldCheck fc) {
        Alert alert = fc.getAlert();
        String imageUrl = (fc.getImagePath() != null && !fc.getImagePath().isBlank())
                ? "/api/field-checks/" + fc.getId() + "/image"
                : null;
        Double lat = fc.getLocation() != null ? fc.getLocation().getY() : null;
        Double lon = fc.getLocation() != null ? fc.getLocation().getX() : null;

        return new FieldCheckResponse(
                fc.getId(),
                alert.getId(),
                alert.getAlertCode(),
                alert.getStatus(),
                alert.getSurvey().getId(),
                alert.getSurvey().getSurveyCode(),
                alert.getSurvey().getPlot().getId(),
                alert.getSurvey().getPlot().getName(),
                alert.getUnit().getUnitCode(),
                fc.getInspector(),
                fc.getCheckedAt(),
                fc.getConclusion(),
                fc.getNotes(),
                imageUrl,
                lat,
                lon,
                fc.getCreatedAt()
        );
    }

    public record FieldCheckImage(Resource resource, String mediaType) {
    }
}
