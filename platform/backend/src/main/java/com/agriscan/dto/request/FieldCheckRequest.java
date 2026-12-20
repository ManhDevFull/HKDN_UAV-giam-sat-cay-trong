package com.agriscan.dto.request;

import jakarta.validation.constraints.NotBlank;
import jakarta.validation.constraints.NotNull;
import jakarta.validation.constraints.Size;

import java.time.OffsetDateTime;
import java.util.UUID;

public record FieldCheckRequest(
        @NotNull(message = "alertId is required")
        UUID alertId,

        @NotBlank(message = "inspector is required")
        @Size(max = 150, message = "inspector must be at most 150 characters")
        String inspector,

        OffsetDateTime checkedAt,

        @NotBlank(message = "conclusion is required")
        String conclusion,

        String notes,

        Double latitude,

        Double longitude,

        Boolean markAlertVerified
) {
    public boolean shouldMarkAlertVerified() {
        return markAlertVerified == null || markAlertVerified;
    }
}
