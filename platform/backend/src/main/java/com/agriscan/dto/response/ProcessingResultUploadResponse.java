package com.agriscan.dto.response;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.UUID;

public record ProcessingResultUploadResponse(
        UUID surveyId,
        String surveyCode,
        String processingStatus,
        boolean replaced,
        int filesSaved,
        int analysisUnitsCreated,
        int analysisUnitsReused,
        int indexValuesSaved,
        int alertsSaved,
        List<String> storedFiles,
        List<String> warnings,
        OffsetDateTime importedAt
) {
}
