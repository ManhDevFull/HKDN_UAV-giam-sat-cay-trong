package com.agriscan.dto.response;

import com.fasterxml.jackson.databind.JsonNode;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.UUID;

public record SurveyResultsResponse(
        UUID surveyId,
        UUID plotId,
        String plotName,
        String surveyCode,
        String processingStatus,
        OffsetDateTime startedAt,
        OffsetDateTime endedAt,
        String operator,
        String cameraFilter,
        Boolean syntheticDemo,
        List<List<Double>> orthomosaicBounds,
        String orthomosaicUrl,
        String ndviPreviewUrl,
        String orthoPreviewUrl,
        String orthomosaicDownloadUrl,
        String ndviDownloadUrl,
        String vegetationMaskDownloadUrl,
        String gridDownloadUrl,
        String statisticsDownloadUrl,
        String alertsDownloadUrl,
        String processingReportDownloadUrl,
        JsonNode processingReport,
        long analysisUnitCount,
        long alertCount,
        List<IndexValueSummaryResponse> indexValues
) {
}
