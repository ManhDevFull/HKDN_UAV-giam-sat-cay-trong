package com.agriscan.exception;

import lombok.Getter;

import java.util.List;

@Getter
public class ImportValidationException extends RuntimeException {

    private final List<RowValidationError> rowErrors;

    public ImportValidationException(String message, List<RowValidationError> rowErrors) {
        super(message);
        this.rowErrors = List.copyOf(rowErrors);
    }
}
