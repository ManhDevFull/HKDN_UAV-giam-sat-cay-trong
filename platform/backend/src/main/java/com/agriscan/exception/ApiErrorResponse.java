package com.agriscan.exception;

import com.fasterxml.jackson.annotation.JsonInclude;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.Map;

@JsonInclude(JsonInclude.Include.NON_NULL)
public record ApiErrorResponse(
        OffsetDateTime timestamp,
        int status,
        String error,
        String message,
        String path,
        Map<String, String> validationErrors,
        List<RowValidationError> rowErrors
) {
    public ApiErrorResponse(int status, String error, String message, String path) {
        this(OffsetDateTime.now(), status, error, message, path, null, null);
    }

    public ApiErrorResponse(int status, String error, String message, String path, Map<String, String> validationErrors) {
        this(OffsetDateTime.now(), status, error, message, path, validationErrors, null);
    }

    public ApiErrorResponse(
            int status,
            String error,
            String message,
            String path,
            Map<String, String> validationErrors,
            List<RowValidationError> rowErrors
    ) {
        this(OffsetDateTime.now(), status, error, message, path, validationErrors, rowErrors);
    }
}
