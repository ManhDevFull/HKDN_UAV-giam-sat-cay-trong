package com.agriscan.dto.response;

import com.fasterxml.jackson.databind.JsonNode;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.UUID;

public record AlertResponse(
        UUID id,
        UUID surveyId,
        String surveyCode,
        UUID plotId,
        String plotName,
        UUID unitId,
        String unitCode,
        String alertCode,
        String anomalyType,
        String indexName,
        Double observedValue,
        Double referenceValue,
        String severity,
        Double priorityScore,
        JsonNode geometry,
        List<Double> center,
        List<List<Double>> bounds,
        String status,
        String reason,
        OffsetDateTime createdAt
) {
}
