package com.agriscan.controller;

import com.agriscan.dto.request.SurveyRequest;
import com.agriscan.dto.request.SurveyUpdateRequest;
import com.agriscan.dto.response.ProcessingResultUploadResponse;
import com.agriscan.dto.response.SurveyResponse;
import com.agriscan.dto.response.SurveyResultsResponse;
import com.agriscan.service.ProcessingResultService;
import com.agriscan.service.SurveyService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.core.io.Resource;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.domain.Sort;
import org.springframework.data.web.PageableDefault;
import org.springframework.http.*;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

import java.util.UUID;

@RestController
@RequestMapping("/api/surveys")
@RequiredArgsConstructor
public class SurveyController {

    private final SurveyService surveyService;
    private final ProcessingResultService processingResultService;

    @GetMapping
    public ResponseEntity<Page<SurveyResponse>> getSurveys(
            @RequestParam(required = false) UUID plotId,
            @RequestParam(required = false) String status,
            @PageableDefault(size = 20, sort = "startedAt", direction = Sort.Direction.DESC) Pageable pageable
    ) {
        return ResponseEntity.ok(surveyService.getSurveys(plotId, status, pageable));
    }

    @PostMapping
    public ResponseEntity<SurveyResponse> createSurvey(@Valid @RequestBody SurveyRequest request) {
        return ResponseEntity.status(HttpStatus.CREATED).body(surveyService.createSurvey(request));
    }

    @GetMapping("/{id}")
    public ResponseEntity<SurveyResponse> getSurveyById(@PathVariable UUID id) {
        return ResponseEntity.ok(surveyService.getSurveyById(id));
    }

    @PutMapping("/{id}")
    public ResponseEntity<SurveyResponse> updateSurvey(
            @PathVariable UUID id,
            @Valid @RequestBody SurveyUpdateRequest request
    ) {
        return ResponseEntity.ok(surveyService.updateSurvey(id, request));
    }

    @DeleteMapping("/{id}")
    public ResponseEntity<Void> deleteSurvey(@PathVariable UUID id) {
        surveyService.deleteSurvey(id);
        return ResponseEntity.noContent().build();
    }

    @PostMapping(value = "/{id}/processing-results", consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<ProcessingResultUploadResponse> uploadProcessingResults(
            @PathVariable UUID id,
            @RequestPart(value = "orthomosaic", required = false) MultipartFile orthomosaic,
            @RequestPart(value = "ndvi", required = false) MultipartFile ndvi,
            @RequestPart(value = "vegetationMask", required = false) MultipartFile vegetationMask,
            @RequestPart(value = "ndviPreview", required = false) MultipartFile ndviPreview,
            @RequestPart(value = "orthoPreview", required = false) MultipartFile orthoPreview,
            @RequestPart(value = "grid", required = false) MultipartFile grid,
            @RequestPart(value = "statistics", required = false) MultipartFile statistics,
            @RequestPart(value = "alerts", required = false) MultipartFile alerts,
            @RequestPart(value = "processingReport", required = false) MultipartFile processingReport,
            @RequestParam(value = "replace", defaultValue = "false") boolean replace
    ) {
        ProcessingResultService.UploadPayload payload = new ProcessingResultService.UploadPayload(
                orthomosaic,
                ndvi,
                vegetationMask,
                ndviPreview,
                orthoPreview,
                grid,
                statistics,
                alerts,
                processingReport,
                replace
        );
        return ResponseEntity.ok(processingResultService.importProcessingResults(id, payload));
    }

    @GetMapping("/{id}/results")
    public ResponseEntity<SurveyResultsResponse> getSurveyResults(@PathVariable UUID id) {
        return ResponseEntity.ok(processingResultService.getSurveyResults(id));
    }

    @GetMapping("/{id}/files/{fileKey}")
    public ResponseEntity<Resource> downloadSurveyFile(
            @PathVariable UUID id,
            @PathVariable String fileKey
    ) {
        ProcessingResultService.StoredFileDownload download = processingResultService.loadSurveyFile(id, fileKey);
        return ResponseEntity.ok()
                .contentType(MediaType.parseMediaType(download.contentType()))
                .header(HttpHeaders.CONTENT_DISPOSITION,
                        ContentDisposition.inline().filename(download.filename()).build().toString())
                .body(download.resource());
    }
}
