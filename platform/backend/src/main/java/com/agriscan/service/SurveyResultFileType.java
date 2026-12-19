package com.agriscan.service;

import com.agriscan.exception.BadRequestException;
import lombok.Getter;

import java.util.Arrays;
import java.util.List;
import java.util.Locale;

@Getter
public enum SurveyResultFileType {
    ORTHOMOSAIC("orthomosaic", "orthomosaic", List.of(".tif", ".tiff", ".png", ".jpg", ".jpeg")),
    NDVI("ndvi", "ndvi", List.of(".tif", ".tiff", ".png", ".jpg", ".jpeg")),
    VEGETATION_MASK("vegetation-mask", "vegetation_mask", List.of(".tif", ".tiff")),
    ORTHO_PREVIEW("ortho-preview", "ortho_preview", List.of(".png", ".jpg", ".jpeg", ".webp")),
    NDVI_PREVIEW("ndvi-preview", "ndvi_preview", List.of(".png", ".jpg", ".jpeg", ".webp")),
    GRID("grid", "grid", List.of(".geojson", ".json")),
    STATISTICS("statistics", "statistics", List.of(".json", ".csv", ".xlsx")),
    ALERTS("alerts", "alerts", List.of(".geojson", ".json")),
    PROCESSING_REPORT("processing-report", "summary", List.of(".json"));

    private final String key;
    private final String baseName;
    private final List<String> allowedExtensions;

    SurveyResultFileType(String key, String baseName, List<String> allowedExtensions) {
        this.key = key;
        this.baseName = baseName;
        this.allowedExtensions = allowedExtensions;
    }

    public static SurveyResultFileType fromKey(String key) {
        if (key == null || key.isBlank()) {
            throw new BadRequestException("File key is required");
        }
        String normalized = key.trim().toLowerCase(Locale.ROOT);
        return Arrays.stream(values())
                .filter(type -> type.key.equals(normalized))
                .findFirst()
                .orElseThrow(() -> new BadRequestException("Unsupported survey file type: " + key));
    }

    public String defaultExtension() {
        return allowedExtensions.get(0);
    }
}
