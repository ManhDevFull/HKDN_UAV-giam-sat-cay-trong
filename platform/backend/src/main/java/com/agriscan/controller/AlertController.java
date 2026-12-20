package com.agriscan.controller;

import com.agriscan.dto.request.AlertStatusUpdateRequest;
import com.agriscan.dto.response.AlertResponse;
import com.agriscan.exception.BadRequestException;
import com.agriscan.service.AlertService;
import com.agriscan.service.WorkOrderExportService;
import jakarta.validation.Valid;
import lombok.RequiredArgsConstructor;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.domain.Sort;
import org.springframework.data.web.PageableDefault;
import org.springframework.http.HttpHeaders;
import org.springframework.http.MediaType;
import org.springframework.http.ResponseEntity;
import org.springframework.web.bind.annotation.*;

import java.time.LocalDate;
import java.util.List;
import java.util.Locale;
import java.util.UUID;

@RestController
@RequestMapping("/api/alerts")
@RequiredArgsConstructor
public class AlertController {

    private final AlertService alertService;
    private final WorkOrderExportService workOrderExportService;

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

    @GetMapping("/work-order/export")
    public ResponseEntity<byte[]> exportWorkOrder(
            @RequestParam(defaultValue = "xlsx") String format,
            @RequestParam(required = false) List<UUID> alertIds,
            @RequestParam(required = false) UUID surveyId,
            @RequestParam(required = false) UUID plotId,
            @RequestParam(required = false) String status,
            @RequestParam(required = false) String severity,
            @RequestParam(required = false) String assignee,
            @RequestParam(required = false) String note
    ) {
        List<AlertResponse> alerts = workOrderExportService.resolveAlertsForExport(
                alertIds, surveyId, plotId, status, severity
        );
        String fmt = format.trim().toLowerCase(Locale.ROOT);
        String dateTag = LocalDate.now().toString();

        if ("csv".equals(fmt)) {
            byte[] bytes = workOrderExportService.exportCsv(alerts, assignee, note);
            return ResponseEntity.ok()
                    .contentType(MediaType.parseMediaType("text/csv; charset=UTF-8"))
                    .header(HttpHeaders.CONTENT_DISPOSITION, "attachment; filename=\"phieu-giao-viec-" + dateTag + ".csv\"")
                    .header("X-Content-Type-Options", "nosniff")
                    .body(bytes);
        }
        if ("xlsx".equals(fmt)) {
            byte[] bytes = workOrderExportService.exportXlsx(alerts, assignee, note);
            return ResponseEntity.ok()
                    .contentType(MediaType.parseMediaType(
                            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"))
                    .header(HttpHeaders.CONTENT_DISPOSITION, "attachment; filename=\"phieu-giao-viec-" + dateTag + ".xlsx\"")
                    .header("X-Content-Type-Options", "nosniff")
                    .body(bytes);
        }
        throw new BadRequestException("Unsupported export format '" + format + "'. Allowed: xlsx, csv");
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
