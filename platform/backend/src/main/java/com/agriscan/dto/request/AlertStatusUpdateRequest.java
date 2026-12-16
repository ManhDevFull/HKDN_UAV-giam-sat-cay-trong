package com.agriscan.dto.request;

import jakarta.validation.constraints.NotBlank;

public record AlertStatusUpdateRequest(
        @NotBlank(message = "status is required")
        String status
) {
}
