package com.agriscan.service;

import com.agriscan.dto.request.AlertStatusUpdateRequest;
import com.agriscan.dto.response.AlertResponse;
import com.agriscan.entity.Alert;
import com.agriscan.exception.BadRequestException;
import com.agriscan.exception.ResourceNotFoundException;
import com.agriscan.mapper.GeoJsonMapper;
import com.agriscan.repository.AlertRepository;
import lombok.RequiredArgsConstructor;
import org.locationtech.jts.geom.Envelope;
import org.locationtech.jts.geom.Geometry;
import org.locationtech.jts.geom.Point;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.util.List;
import java.util.Locale;
import java.util.Set;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class AlertService {

    private static final Set<String> VALID_STATUSES = Set.of(
            "PENDING", "ASSIGNED", "INSPECTING", "VERIFIED", "DISMISSED"
    );
    private static final Set<String> VALID_SEVERITIES = Set.of("low", "medium", "high");

    private final AlertRepository alertRepository;
    private final GeoJsonMapper geoJsonMapper;

    @Transactional(readOnly = true)
    public Page<AlertResponse> getAlerts(
            UUID surveyId,
            UUID plotId,
            String status,
            String severity,
            Pageable pageable
    ) {
        String normalizedStatus = normalizeStatusFilter(status);
        String normalizedSeverity = normalizeSeverityFilter(severity);
        return alertRepository.findFiltered(surveyId, plotId, normalizedStatus, normalizedSeverity, pageable)
                .map(this::toResponse);
    }

    @Transactional(readOnly = true)
    public AlertResponse getAlertById(UUID id) {
        Alert alert = alertRepository.findWithDetailsById(id)
                .orElseThrow(() -> new ResourceNotFoundException("Alert not found with id: " + id));
        return toResponse(alert);
    }

    @Transactional
    public AlertResponse updateAlertStatus(UUID id, AlertStatusUpdateRequest request) {
        Alert alert = alertRepository.findWithDetailsById(id)
                .orElseThrow(() -> new ResourceNotFoundException("Alert not found with id: " + id));
        String normalized = normalizeRequiredStatus(request.status());
        alert.setStatus(normalized);
        Alert saved = alertRepository.save(alert);
        return toResponse(saved);
    }

    private String normalizeStatusFilter(String status) {
        if (status == null || status.isBlank()) {
            return null;
        }
        return normalizeRequiredStatus(status);
    }

    private String normalizeRequiredStatus(String status) {
        String upper = status.trim().toUpperCase(Locale.ROOT);
        if (!VALID_STATUSES.contains(upper)) {
            throw new BadRequestException("Invalid alert status '" + status + "'. Allowed: " + VALID_STATUSES);
        }
        return upper;
    }

    private String normalizeSeverityFilter(String severity) {
        if (severity == null || severity.isBlank()) {
            return null;
        }
        String lower = severity.trim().toLowerCase(Locale.ROOT);
        if (!VALID_SEVERITIES.contains(lower)) {
            throw new BadRequestException("Invalid alert severity '" + severity + "'. Allowed: " + VALID_SEVERITIES);
        }
        return lower;
    }

    private AlertResponse toResponse(Alert alert) {
        Geometry geom = alert.getGeometry();
        List<Double> center = null;
        List<List<Double>> bounds = null;
        if (geom != null && !geom.isEmpty()) {
            Point centroid = geom.getCentroid();
            if (centroid != null && !centroid.isEmpty()) {
                center = List.of(centroid.getY(), centroid.getX());
            }
            Envelope env = geom.getEnvelopeInternal();
            if (env != null && !env.isNull()) {
                bounds = List.of(
                        List.of(env.getMinY(), env.getMinX()),
                        List.of(env.getMaxY(), env.getMaxX())
                );
            }
        }

        return new AlertResponse(
                alert.getId(),
                alert.getSurvey().getId(),
                alert.getSurvey().getSurveyCode(),
                alert.getSurvey().getPlot().getId(),
                alert.getSurvey().getPlot().getName(),
                alert.getUnit().getId(),
                alert.getUnit().getUnitCode(),
                alert.getAlertCode(),
                alert.getAnomalyType(),
                alert.getIndexName(),
                alert.getObservedValue(),
                alert.getReferenceValue(),
                alert.getSeverity(),
                alert.getPriorityScore(),
                geoJsonMapper.toGeoJson(geom),
                center,
                bounds,
                alert.getStatus(),
                alert.getReason(),
                alert.getCreatedAt()
        );
    }
}
