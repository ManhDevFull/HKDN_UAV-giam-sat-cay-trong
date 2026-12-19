package com.agriscan.mapper;

import com.agriscan.dto.response.SurveyResponse;
import com.agriscan.entity.Survey;
import org.springframework.stereotype.Component;

import java.util.UUID;

@Component
public class SurveyMapper {

    public SurveyResponse toResponse(Survey survey) {
        UUID id = survey.getId();
        return new SurveyResponse(
                id,
                survey.getPlot().getId(),
                survey.getPlot().getName(),
                survey.getSurveyCode(),
                survey.getStartedAt(),
                survey.getEndedAt(),
                survey.getAcquisitionMethod(),
                survey.getOperator(),
                survey.getCameraModel(),
                survey.getCameraFilter(),
                survey.getProcessingStatus(),
                toPublicFileRef(id, "processing-report", survey.getMetadataPath()),
                toPublicFileRef(id, "orthomosaic", survey.getOrthomosaicPath()),
                toPublicFileRef(id, "ortho-preview", survey.getOrthoPreviewPath()),
                toPublicFileRef(id, "ndvi", survey.getNdviPath()),
                survey.getCreatedAt()
        );
    }

    private String toPublicFileRef(UUID surveyId, String fileKey, String storedPath) {
        if (storedPath == null || storedPath.isBlank()) {
            return null;
        }
        String trimmed = storedPath.trim();
        if (trimmed.startsWith("http://") || trimmed.startsWith("https://")
                || trimmed.startsWith("/api/") || trimmed.startsWith("/storage/")) {
            return trimmed;
        }
        return "/api/surveys/" + surveyId + "/files/" + fileKey;
    }
}
