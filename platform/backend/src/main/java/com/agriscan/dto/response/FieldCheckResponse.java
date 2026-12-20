package com.agriscan.dto.response;

import java.time.OffsetDateTime;
import java.util.UUID;

public record FieldCheckResponse(
        UUID id,
        UUID alertId,
        String alertCode,
        String alertStatus,
        UUID surveyId,
        String surveyCode,
        UUID plotId,
        String plotName,
        String unitCode,
        String inspector,
        OffsetDateTime checkedAt,
        String conclusion,
        String notes,
        String imageUrl,
        Double latitude,
        Double longitude,
        OffsetDateTime createdAt
) {
}
