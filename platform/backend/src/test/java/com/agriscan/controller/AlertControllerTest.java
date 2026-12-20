package com.agriscan.controller;

import com.agriscan.dto.response.AlertResponse;
import com.agriscan.service.AlertService;
import com.agriscan.service.WorkOrderExportService;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.data.domain.PageImpl;
import org.springframework.data.domain.Pageable;
import org.springframework.http.MediaType;
import org.springframework.test.web.servlet.MockMvc;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.UUID;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.patch;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.content;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.header;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.jsonPath;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.status;

@WebMvcTest(AlertController.class)
class AlertControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @MockBean
    private AlertService alertService;

    @MockBean
    private WorkOrderExportService workOrderExportService;

    private AlertResponse sampleAlertResponse(UUID id, String status) throws Exception {
        ObjectMapper mapper = new ObjectMapper();
        return new AlertResponse(
                id,
                UUID.randomUUID(),
                "SRV-001",
                UUID.randomUUID(),
                "Vườn A",
                UUID.randomUUID(),
                "plot-a:1:1",
                "ALT-001",
                "absolute",
                "NDVI",
                0.22,
                0.51,
                "high",
                92.5,
                mapper.readTree("{\"type\":\"Polygon\",\"coordinates\":[[[106.76,10.85],[106.761,10.85],[106.761,10.851],[106.76,10.851],[106.76,10.85]]]}"),
                List.of(10.8505, 106.7605),
                List.of(List.of(10.85, 106.76), List.of(10.851, 106.761)),
                status,
                "Low NDVI anomaly",
                OffsetDateTime.now()
        );
    }

    @Test
    void getAlerts_returnsPaginatedAlerts() throws Exception {
        UUID alertId = UUID.randomUUID();
        when(alertService.getAlerts(any(), any(), any(), any(), any(Pageable.class)))
                .thenReturn(new PageImpl<>(List.of(sampleAlertResponse(alertId, "PENDING"))));

        mockMvc.perform(get("/api/alerts").param("status", "PENDING"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.content[0].alertCode").value("ALT-001"))
                .andExpect(jsonPath("$.content[0].center[0]").value(10.8505))
                .andExpect(jsonPath("$.content[0].bounds[0][0]").value(10.85));
    }

    @Test
    void updateAlertStatus_returnsUpdatedAlert() throws Exception {
        UUID alertId = UUID.randomUUID();
        when(alertService.updateAlertStatus(eq(alertId), any()))
                .thenReturn(sampleAlertResponse(alertId, "VERIFIED"));

        mockMvc.perform(patch("/api/alerts/{id}/status", alertId)
                        .contentType(MediaType.APPLICATION_JSON)
                        .content("{\"status\":\"VERIFIED\"}"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.status").value("VERIFIED"));
    }

    @Test
    void exportWorkOrder_xlsxAndCsvReturnAttachmentHeadersAndRejectInvalidFormat() throws Exception {
        when(workOrderExportService.resolveAlertsForExport(any(), any(), any(), any(), any()))
                .thenReturn(List.of());
        when(workOrderExportService.exportXlsx(any(), any(), any()))
                .thenReturn(new byte[]{0x50, 0x4B, 0x03, 0x04});
        when(workOrderExportService.exportCsv(any(), any(), any()))
                .thenReturn("STT,Mã cảnh báo\n".getBytes());

        mockMvc.perform(get("/api/alerts/work-order/export").param("format", "xlsx"))
                .andExpect(status().isOk())
                .andExpect(header().string("X-Content-Type-Options", "nosniff"))
                .andExpect(content().contentType("application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"));

        mockMvc.perform(get("/api/alerts/work-order/export").param("format", "csv"))
                .andExpect(status().isOk())
                .andExpect(header().string("X-Content-Type-Options", "nosniff"));

        mockMvc.perform(get("/api/alerts/work-order/export").param("format", "pdf"))
                .andExpect(status().isBadRequest());
    }
}
