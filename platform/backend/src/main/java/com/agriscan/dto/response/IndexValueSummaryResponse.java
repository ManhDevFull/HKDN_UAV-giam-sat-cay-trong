package com.agriscan.dto.response;

import java.util.UUID;

public record IndexValueSummaryResponse(
        UUID id,
        String unitCode,
        String indexName,
        Double meanValue,
        Double medianValue,
        Double stdValue,
        Double minValue,
        Double maxValue,
        Integer pixelCount,
        Double centerLat,
        Double centerLon
) {
}
