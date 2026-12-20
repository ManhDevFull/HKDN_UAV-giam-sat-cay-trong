package com.agriscan.controller;

import com.agriscan.dto.request.FieldCheckRequest;
import com.agriscan.dto.response.FieldCheckResponse;
import com.agriscan.service.FieldCheckService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.core.io.Resource;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.domain.Sort;
import org.springframework.data.web.PageableDefault;
import org.springframework.http.HttpHeaders;
import org.springframework.http.HttpStatus;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;
import org.springframework.web.multipart.MultipartFile;

import java.util.UUID;

@RestController
@RequestMapping("/api/field-checks")
@RequiredArgsConstructor
public class FieldCheckController {

    private final FieldCheckService fieldCheckService;

    @GetMapping
    public ResponseEntity<Page<FieldCheckResponse>> listFieldChecks(
            @RequestParam(required = false) UUID alertId,
            @RequestParam(required = false) UUID surveyId,
            @RequestParam(required = false) UUID plotId,
            @RequestParam(required = false) String conclusion,
            @PageableDefault(size = 20, sort = "checkedAt", direction = Sort.Direction.DESC) Pageable pageable
    ) {
        return ResponseEntity.ok(fieldCheckService.listFieldChecks(alertId, surveyId, plotId, conclusion, pageable));
    }

    @GetMapping("/{id}")
    public ResponseEntity<FieldCheckResponse> getFieldCheckById(@PathVariable UUID id) {
        return ResponseEntity.ok(fieldCheckService.getFieldCheckById(id));
    }

    @PostMapping(consumes = MediaType.MULTIPART_FORM_DATA_VALUE)
    public ResponseEntity<FieldCheckResponse> createFieldCheckMultipart(
            @Valid @RequestPart("data") FieldCheckRequest request,
            @RequestPart(value = "image", required = false) MultipartFile image
    ) {
        FieldCheckResponse created = fieldCheckService.createFieldCheck(request, image);
        return ResponseEntity.status(HttpStatus.CREATED).body(created);
    }

    @PostMapping(path = "/json", consumes = MediaType.APPLICATION_JSON_VALUE)
    public ResponseEntity<FieldCheckResponse> createFieldCheckJson(
            @Valid @RequestBody FieldCheckRequest request
    ) {
        FieldCheckResponse created = fieldCheckService.createFieldCheck(request, null);
        return ResponseEntity.status(HttpStatus.CREATED).body(created);
    }

    @GetMapping("/{id}/image")
    public ResponseEntity<Resource> getFieldCheckImage(@PathVariable UUID id) {
        FieldCheckService.FieldCheckImage img = fieldCheckService.loadImage(id);
        return ResponseEntity.ok()
                .contentType(MediaType.parseMediaType(img.mediaType()))
                .header(HttpHeaders.CONTENT_DISPOSITION, "inline")
                .header("X-Content-Type-Options", "nosniff")
                .body(img.resource());
    }
}
