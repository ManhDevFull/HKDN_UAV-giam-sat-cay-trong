package com.agriscan.dto.request;

import jakarta.validation.constraints.Pattern;
import jakarta.validation.constraints.Size;

import java.time.OffsetDateTime;

public record SurveyUpdateRequest(
        @Size(max = 100, message = "surveyCode must not exceed 100 characters")
        String surveyCode,

        OffsetDateTime startedAt,

        OffsetDateTime endedAt,

        @Pattern(
                regexp = "^(handheld|pole|fixed|drone)$",
                message = "acquisitionMethod must be one of: handheld, pole, fixed, drone"
        )
        String acquisitionMethod,

        @Size(max = 150, message = "operator must not exceed 150 characters")
        String operator,

        @Size(max = 100, message = "cameraModel must not exceed 100 characters")
        String cameraModel,

        @Size(max = 50, message = "cameraFilter must not exceed 50 characters")
        String cameraFilter,

        @Pattern(
                regexp = "^(PENDING|PROCESSING|COMPLETED|FAILED)$",
                message = "processingStatus must be one of: PENDING, PROCESSING, COMPLETED, FAILED"
        )
        String processingStatus
) {
}
