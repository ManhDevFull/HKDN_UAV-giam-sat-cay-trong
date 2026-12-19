package com.agriscan.controller;

import com.agriscan.dto.response.ProcessingResultUploadResponse;
import com.agriscan.dto.response.SurveyResponse;
import com.agriscan.dto.response.SurveyResultsResponse;
import com.agriscan.exception.ImportValidationException;
import com.agriscan.exception.RowValidationError;
import com.agriscan.service.ProcessingResultService;
import com.agriscan.service.SurveyService;
import org.junit.jupiter.api.Test;
import org.springframework.beans.factory.annotation.Autowired;
import org.springframework.boot.test.autoconfigure.web.servlet.WebMvcTest;
import org.springframework.boot.test.mock.mockito.MockBean;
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
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.when;
import static org.springframework.test.web.servlet.request.MockMvcRequestBuilders.*;
import static org.springframework.test.web.servlet.result.MockMvcResultMatchers.*;

@WebMvcTest(SurveyController.class)
class SurveyControllerTest {

    @Autowired
    private MockMvc mockMvc;

    @MockBean
    private SurveyService surveyService;

    @MockBean
    private ProcessingResultService processingResultService;

    @Test
    void getSurveys_returnsPaginatedList() throws Exception {
        UUID surveyId = UUID.randomUUID();
        UUID plotId = UUID.randomUUID();
        SurveyResponse item = new SurveyResponse(
                surveyId, plotId, "Vườn A", "SRV-001",
                OffsetDateTime.now(), null, "drone", "An",
                "Mavic 3M", "NIR", "PENDING", null, null, null, null, OffsetDateTime.now()
        );
        when(surveyService.getSurveys(any(), any(), any(Pageable.class)))
                .thenReturn(new PageImpl<>(List.of(item)));

        mockMvc.perform(get("/api/surveys"))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.content[0].surveyCode").value("SRV-001"));
    }

    @Test
    void uploadProcessingResults_acceptsMultipartAndReturnsImportReport() throws Exception {
        UUID surveyId = UUID.randomUUID();
        ProcessingResultUploadResponse uploadResponse = new ProcessingResultUploadResponse(
                surveyId, "SRV-001", "COMPLETED", false,
                2, 4, 0, 4, 1,
                List.of("/api/surveys/" + surveyId + "/files/statistics", "/api/surveys/" + surveyId + "/files/processing-report"),
                List.of(), OffsetDateTime.now()
        );
        when(processingResultService.importProcessingResults(eq(surveyId), any()))
                .thenReturn(uploadResponse);

        MockMultipartFile report = new MockMultipartFile(
                "processingReport", "summary.json", MediaType.APPLICATION_JSON_VALUE,
                "{\"status\":\"completed\"}".getBytes(StandardCharsets.UTF_8)
        );
        MockMultipartFile stats = new MockMultipartFile(
                "statistics", "statistics.json", MediaType.APPLICATION_JSON_VALUE,
                "{\"records\":[]}".getBytes(StandardCharsets.UTF_8)
        );

        mockMvc.perform(multipart("/api/surveys/{id}/processing-results", surveyId)
                        .file(report)
                        .file(stats))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.processingStatus").value("COMPLETED"))
                .andExpect(jsonPath("$.indexValuesSaved").value(4))
                .andExpect(jsonPath("$.alertsSaved").value(1));
    }

    @Test
    void uploadProcessingResults_returns422WithRowErrorsOnInvalidTabularImport() throws Exception {
        UUID surveyId = UUID.randomUUID();
        when(processingResultService.importProcessingResults(eq(surveyId), any()))
                .thenThrow(new ImportValidationException(
                        "Import failed: 1 row validation error(s) found in CSV",
                        List.of(new RowValidationError(3, "mean_value", "mean_value must be within [-1.0, 1.0], got: 2.5"))
                ));

        MockMultipartFile badCsv = new MockMultipartFile(
                "statistics", "statistics.csv", "text/csv",
                "unit_code,mean_value\nunit-1,2.5\n".getBytes(StandardCharsets.UTF_8)
        );

        mockMvc.perform(multipart("/api/surveys/{id}/processing-results", surveyId)
                        .file(badCsv))
                .andExpect(status().isUnprocessableEntity())
                .andExpect(jsonPath("$.status").value(422))
                .andExpect(jsonPath("$.rowErrors[0].rowNumber").value(3))
                .andExpect(jsonPath("$.rowErrors[0].field").value("mean_value"));
    }

    @Test
    void getSurveyResults_returnsAggregatedSummary() throws Exception {
        UUID surveyId = UUID.randomUUID();
        UUID plotId = UUID.randomUUID();
        SurveyResultsResponse results = new SurveyResultsResponse(
                surveyId, plotId, "Vườn A", "SRV-001", "COMPLETED",
                null, null, null, null,
                false,
                List.of(List.of(10.85, 106.76), List.of(10.851, 106.761)),
                null, "/api/surveys/" + surveyId + "/files/ndvi-preview",
                "/api/surveys/" + surveyId + "/files/ortho-preview",
                "/api/surveys/" + surveyId + "/files/orthomosaic",
                "/api/surveys/" + surveyId + "/files/ndvi",
                null, null, null, null, null, null,
                12L, 2L, List.of()
        );
        when(processingResultService.getSurveyResults(surveyId)).thenReturn(results);

        mockMvc.perform(get("/api/surveys/{id}/results", surveyId))
                .andExpect(status().isOk())
                .andExpect(jsonPath("$.processingStatus").value("COMPLETED"))
                .andExpect(jsonPath("$.syntheticDemo").value(false))
                .andExpect(jsonPath("$.orthomosaicBounds[0][0]").value(10.85))
                .andExpect(jsonPath("$.analysisUnitCount").value(12))
                .andExpect(jsonPath("$.alertCount").value(2));
    }
}
