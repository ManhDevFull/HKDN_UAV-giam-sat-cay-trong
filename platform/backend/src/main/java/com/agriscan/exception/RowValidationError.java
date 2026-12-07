package com.agriscan.exception;

public record RowValidationError(
        int rowNumber,
        String field,
        String message
) {
}
