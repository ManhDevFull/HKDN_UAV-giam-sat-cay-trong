package com.agriscan.controller;

import com.agriscan.dto.request.AlertStatusUpdateRequest;
import com.agriscan.dto.response.AlertResponse;
import com.agriscan.service.AlertService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.domain.Sort;
import org.springframework.data.web.PageableDefault;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.util.UUID;

@RestController
@RequestMapping("/api/alerts")
@RequiredArgsConstructor
public class AlertController {

    private final AlertService alertService;

    @GetMapping
    public ResponseEntity<Page<AlertResponse>> getAlerts(
            @RequestParam(required = false) UUID surveyId,
            @RequestParam(required = false) UUID plotId,
            @RequestParam(required = false) String status,
            @RequestParam(required = false) String severity,
            @PageableDefault(size = 20, sort = "priorityScore", direction = Sort.Direction.DESC) Pageable pageable
    ) {
        return ResponseEntity.ok(alertService.getAlerts(surveyId, plotId, status, severity, pageable));
    }

    @GetMapping("/{id}")
    public ResponseEntity<AlertResponse> getAlertById(@PathVariable UUID id) {
        return ResponseEntity.ok(alertService.getAlertById(id));
    }

    @PatchMapping("/{id}/status")
    public ResponseEntity<AlertResponse> updateAlertStatus(
            @PathVariable UUID id,
            @Valid @RequestBody AlertStatusUpdateRequest request
    ) {
        return ResponseEntity.ok(alertService.updateAlertStatus(id, request));
    }
}
