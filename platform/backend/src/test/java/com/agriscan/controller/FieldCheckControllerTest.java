package com.agriscan.controller;

import com.agriscan.dto.response.FieldCheckResponse;
import com.agriscan.service.FieldCheckService;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.mock.mockito.MockBean;
import org.springframework.core.io.ByteArrayResource;
import org.springframework.data.domain.PageImpl;
import org.springframework.data.domain.Pageable;
import org.springframework.http.MediaType;
import org.springframework.mock.web.MockMultipartFile;
import org.springframework.test.web.servlet.MockMvc;

import java.nio.charset.StandardCharsets;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.UUID;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.get;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.multipart;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.post;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@WebMvcTest(FieldCheckController.class)
class FieldCheckControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @MockBean
    private FieldCheckService fieldCheckService;

    private FieldCheckResponse sampleResponse(UUID id, UUID alertId) {
        return new FieldCheckResponse(
                id,
                alertId,
                "ALT-001",
                "VERIFIED",
                UUID.randomUUID(),
                "SRV-001",
                UUID.randomUUID(),
                "Vườn sài đất",
                "plot-saidat-01:1:1",
                "Nguyễn Văn A",
                OffsetDateTime.now(),
                "WATER_STRESS",
                "Đất khô cục bộ",
                "/api/field-checks/" + id + "/image",
                16.07715,
                108.21315,
                OffsetDateTime.now()
        );
    }

    @Test
    void listFieldChecks_returnsPaginatedHistory() throws Exception {
        UUID fcId = UUID.randomUUID();
        UUID alertId = UUID.randomUUID();
        when(fieldCheckService.listFieldChecks(any(), any(), any(), any(), any(Pageable.class)))
                .thenReturn(new PageImpl<>(List.of(sampleResponse(fcId, alertId))));

        mockMvc.perform(get("/api/field-checks"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.content[0].alertCode").value("ALT-001"))
                .andExpect(jsonPath("$.content[0].conclusion").value("WATER_STRESS"));
    }

    @Test
    void createFieldCheckMultipart_returnsCreated() throws Exception {
        UUID fcId = UUID.randomUUID();
        UUID alertId = UUID.randomUUID();
        when(fieldCheckService.createFieldCheck(any(), any()))
                .thenReturn(sampleResponse(fcId, alertId));

        String json = """
                {
                  "alertId": "%s",
                  "inspector": "Nguyễn Văn A",
                  "conclusion": "WATER_STRESS",
                  "latitude": 16.07715,
                  "longitude": 108.21315,
                  "markAlertVerified": true
                }
                """.formatted(alertId);

        MockMultipartFile dataPart = new MockMultipartFile(
                "data", "", MediaType.APPLICATION_JSON_VALUE, json.getBytes(StandardCharsets.UTF_8)
        );
        MockMultipartFile imgPart = new MockMultipartFile(
                "image", "photo.png", MediaType.IMAGE_PNG_VALUE, new byte[]{(byte) 0x89, 'P', 'N', 'G'}
        );

        mockMvc.perform(multipart("/api/field-checks").file(dataPart).file(imgPart))
                .andExpect(status().isCreated())
                .andExpect(jsonPath("$.inspector").value("Nguyễn Văn A"))
                .andExpect(jsonPath("$.alertStatus").value("VERIFIED"));
    }

    @Test
    void createFieldCheckJson_rejectsBlankInspector() throws Exception {
        String invalidJson = """
                {
                  "alertId": "%s",
                  "inspector": "   ",
                  "conclusion": "NORMAL"
                }
                """.formatted(UUID.randomUUID());

        mockMvc.perform(post("/api/field-checks/json")
                        .contentType(MediaType.APPLICATION_JSON)
                        .content(invalidJson))
                .andExpect(status().isBadRequest());
    }

    @Test
    void getFieldCheckImage_setsInlineAndNoSniffHeaders() throws Exception {
        UUID fcId = UUID.randomUUID();
        when(fieldCheckService.loadImage(fcId))
                .thenReturn(new FieldCheckService.FieldCheckImage(
                        new ByteArrayResource(new byte[]{1, 2, 3}),
                        "image/png"
                ));

        mockMvc.perform(get("/api/field-checks/{id}/image", fcId))
                .andExpect(status().isOk())
                .andExpect(header().string("X-Content-Type-Options", "nosniff"))
                .andExpect(content().contentType(MediaType.IMAGE_PNG));
    }
}
