package com.agriscan.service;

import com.agriscan.dto.request.SurveyRequest;
import com.agriscan.dto.request.SurveyUpdateRequest;
import com.agriscan.dto.response.SurveyResponse;
import com.agriscan.entity.Plot;
import com.agriscan.entity.Survey;
import com.agriscan.exception.BadRequestException;
import com.agriscan.exception.ConflictException;
import com.agriscan.exception.ResourceNotFoundException;
import com.agriscan.mapper.SurveyMapper;
import com.agriscan.repository.AlertRepository;
import com.agriscan.repository.IndexValueRepository;
import com.agriscan.repository.PlotRepository;
import com.agriscan.repository.SurveyRepository;
import lombok.RequiredArgsConstructor;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.stereotype.Service;
import org.springframework.transaction.annotation.Transactional;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class SurveyService {

    private final SurveyRepository surveyRepository;
    private final PlotRepository plotRepository;
    private final IndexValueRepository indexValueRepository;
    private final AlertRepository alertRepository;
    private final SurveyMapper surveyMapper;
    private final StorageService storageService;

    @Transactional(readOnly = true)
    public Page<SurveyResponse> getSurveys(UUID plotId, String status, Pageable pageable) {
        return surveyRepository.searchSurveys(plotId, status, pageable)
                .map(surveyMapper::toResponse);
    }

    @Transactional(readOnly = true)
    public List<SurveyResponse> getSurveysByPlotId(UUID plotId) {
        if (!plotRepository.existsById(plotId)) {
            throw new ResourceNotFoundException("Plot not found with id: " + plotId);
        }
        return surveyRepository.findByPlotIdOrderByStartedAtDesc(plotId)
                .stream()
                .map(surveyMapper::toResponse)
                .toList();
    }

    @Transactional(readOnly = true)
    public SurveyResponse getSurveyById(UUID id) {
        Survey survey = surveyRepository.findWithPlotById(id)
                .orElseThrow(() -> new ResourceNotFoundException("Survey not found with id: " + id));
        return surveyMapper.toResponse(survey);
    }

    @Transactional
    public SurveyResponse createSurvey(SurveyRequest request) {
        Plot plot = plotRepository.findById(request.plotId())
                .orElseThrow(() -> new ResourceNotFoundException("Plot not found with id: " + request.plotId()));

        String normalizedCode = request.surveyCode().trim();
        if (surveyRepository.existsBySurveyCode(normalizedCode)) {
            throw new ConflictException("Survey code already exists: " + normalizedCode);
        }

        if (request.endedAt() != null && request.endedAt().isBefore(request.startedAt())) {
            throw new BadRequestException("endedAt cannot be before startedAt");
        }

        Survey survey = Survey.builder()
                .plot(plot)
                .surveyCode(normalizedCode)
                .startedAt(request.startedAt())
                .endedAt(request.endedAt())
                .acquisitionMethod(request.acquisitionMethod())
                .operator(trimToNull(request.operator()))
                .cameraModel(trimToNull(request.cameraModel()))
                .cameraFilter(trimToNull(request.cameraFilter()))
                .processingStatus("PENDING")
                .metadataPath(sanitizeExternalOrApiRef(request.metadataPath()))
                .orthomosaicPath(sanitizeExternalOrApiRef(request.orthomosaicPath()))
                .ndviPath(sanitizeExternalOrApiRef(request.ndviPath()))
                .build();

        Survey saved = surveyRepository.save(survey);
        return surveyMapper.toResponse(saved);
    }

    @Transactional
    public SurveyResponse updateSurvey(UUID id, SurveyUpdateRequest request) {
        Survey survey = surveyRepository.findWithPlotById(id)
                .orElseThrow(() -> new ResourceNotFoundException("Survey not found with id: " + id));

        if (request.surveyCode() != null && !request.surveyCode().isBlank()) {
            String normalizedCode = request.surveyCode().trim();
            if (surveyRepository.existsBySurveyCodeAndIdNot(normalizedCode, id)) {
                throw new ConflictException("Survey code already exists: " + normalizedCode);
            }
            survey.setSurveyCode(normalizedCode);
        }

        OffsetDateTime effectiveStart = request.startedAt() != null ? request.startedAt() : survey.getStartedAt();
        OffsetDateTime effectiveEnd = request.endedAt() != null ? request.endedAt() : survey.getEndedAt();
        if (effectiveEnd != null && effectiveEnd.isBefore(effectiveStart)) {
            throw new BadRequestException("endedAt cannot be before startedAt");
        }

        if (request.startedAt() != null) {
            survey.setStartedAt(request.startedAt());
        }
        if (request.endedAt() != null) {
            survey.setEndedAt(request.endedAt());
        }
        if (request.acquisitionMethod() != null) {
            survey.setAcquisitionMethod(request.acquisitionMethod());
        }
        if (request.operator() != null) {
            survey.setOperator(trimToNull(request.operator()));
        }
        if (request.cameraModel() != null) {
            survey.setCameraModel(trimToNull(request.cameraModel()));
        }
        if (request.cameraFilter() != null) {
            survey.setCameraFilter(trimToNull(request.cameraFilter()));
        }
        if (request.processingStatus() != null) {
            survey.setProcessingStatus(request.processingStatus());
        }

        Survey saved = surveyRepository.save(survey);
        return surveyMapper.toResponse(saved);
    }

    @Transactional
    public void deleteSurvey(UUID id) {
        Survey survey = surveyRepository.findWithPlotById(id)
                .orElseThrow(() -> new ResourceNotFoundException("Survey not found with id: " + id));

        if (indexValueRepository.existsBySurveyId(id) || alertRepository.existsBySurveyId(id)) {
            throw new ConflictException("Cannot delete survey because imported index values or alerts exist");
        }

        UUID plotId = survey.getPlot().getId();
        surveyRepository.delete(survey);
        storageService.deleteSurveyDirectory(plotId, id);
    }

    private String trimToNull(String value) {
        if (value == null) return null;
        String trimmed = value.trim();
        return trimmed.isEmpty() ? null : trimmed;
    }

    /**
     * Prevents clients from injecting arbitrary local filesystem paths via JSON survey creation.
     */
    private String sanitizeExternalOrApiRef(String value) {
        String trimmed = trimToNull(value);
        if (trimmed == null) return null;
        if (trimmed.startsWith("http://") || trimmed.startsWith("https://") || trimmed.startsWith("/api/")) {
            return trimmed;
        }
        throw new BadRequestException("Path references must be an http(s) URL or /api/ resource, not a filesystem path");
    }
}
