package com.agriscan.service;

import com.agriscan.dto.request.FieldCheckRequest;
import com.agriscan.dto.response.AlertResponse;
import com.agriscan.dto.response.FieldCheckResponse;
import com.agriscan.entity.Alert;
import com.agriscan.entity.AnalysisUnit;
import com.agriscan.entity.FieldCheck;
import com.agriscan.entity.Plot;
import com.agriscan.entity.Survey;
import com.agriscan.exception.BadRequestException;
import com.agriscan.repository.AlertRepository;
import com.agriscan.repository.FieldCheckRepository;
import org.apache.poi.xssf.usermodel.XSSFWorkbook;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;

import java.io.ByteArrayInputStream;
import java.nio.charset.StandardCharsets;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.assertj.core.api.Assertions.within;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.verify;
import static org.mockito.Mockito.when;

@ExtendWith(MockitoExtension.class)
class FieldCheckServiceTest {

    @Mock
    private FieldCheckRepository fieldCheckRepository;
    @Mock
    private AlertRepository alertRepository;
    @Mock
    private StorageService storageService;
    @Mock
    private AlertService alertService;

    private FieldCheckService fieldCheckService;
    private WorkOrderExportService workOrderExportService;

    private Alert sampleAlert;

    @BeforeEach
    void setUp() {
        fieldCheckService = new FieldCheckService(fieldCheckRepository, alertRepository, storageService);
        workOrderExportService = new WorkOrderExportService(alertService);

        Plot plot = Plot.builder().id(UUID.randomUUID()).name("Vườn Chuối A1").build();
        Survey survey = Survey.builder().id(UUID.randomUUID()).plot(plot).surveyCode("SRV-2026-01").build();
        AnalysisUnit unit = AnalysisUnit.builder().id(UUID.randomUUID()).unitCode("grid:0:1").build();
        sampleAlert = Alert.builder()
                .id(UUID.randomUUID())
                .survey(survey)
                .unit(unit)
                .alertCode("ALT-001")
                .indexName("NDVI")
                .observedValue(0.24)
                .referenceValue(0.45)
                .severity("high")
                .priorityScore(88.5)
                .status("PENDING")
                .reason("NDVI below threshold")
                .build();
    }

    @Test
    void createFieldCheck_marksAlertVerifiedAndStoresGps() {
        when(alertRepository.findWithDetailsById(sampleAlert.getId())).thenReturn(Optional.of(sampleAlert));
        when(fieldCheckRepository.save(any(FieldCheck.class))).thenAnswer(inv -> {
            FieldCheck fc = inv.getArgument(0);
            fc.setId(UUID.randomUUID());
            fc.setCreatedAt(OffsetDateTime.now());
            return fc;
        });

        FieldCheckRequest req = new FieldCheckRequest(
                sampleAlert.getId(),
                "Nguyễn Văn A",
                OffsetDateTime.now(),
                "water_stress",
                "Lá hơi héo, đất khô",
                10.851,
                106.772,
                true
        );

        FieldCheckResponse resp = fieldCheckService.createFieldCheck(req, null);

        assertThat(resp.conclusion()).isEqualTo("WATER_STRESS");
        assertThat(resp.inspector()).isEqualTo("Nguyễn Văn A");
        assertThat(resp.latitude()).isCloseTo(10.851, within(1e-6));
        assertThat(resp.longitude()).isCloseTo(106.772, within(1e-6));
        assertThat(sampleAlert.getStatus()).isEqualTo("VERIFIED");
        verify(alertRepository).save(sampleAlert);
    }

    @Test
    void createFieldCheck_rejectsInvalidConclusion() {
        when(alertRepository.findWithDetailsById(sampleAlert.getId())).thenReturn(Optional.of(sampleAlert));

        FieldCheckRequest req = new FieldCheckRequest(
                sampleAlert.getId(),
                "Nguyễn Văn A",
                null,
                "UNKNOWN_TYPE",
                null,
                null,
                null,
                true
        );

        assertThatThrownBy(() -> fieldCheckService.createFieldCheck(req, null))
                .isInstanceOf(BadRequestException.class)
                .hasMessageContaining("Invalid conclusion");
    }

    @Test
    void exportWorkOrder_csvAndXlsxContainAlertData() throws Exception {
        AlertResponse alertResp = new AlertResponse(
                sampleAlert.getId(),
                sampleAlert.getSurvey().getId(),
                "SRV-2026-01",
                sampleAlert.getSurvey().getPlot().getId(),
                "Vườn Chuối A1",
                sampleAlert.getUnit().getId(),
                "grid:0:1",
                "ALT-001",
                "absolute",
                "NDVI",
                0.24,
                0.45,
                "high",
                88.5,
                null,
                List.of(10.851, 106.772),
                null,
                "PENDING",
                "NDVI below threshold",
                OffsetDateTime.now()
        );

        byte[] csv = workOrderExportService.exportCsv(List.of(alertResp), "Trần B", "Kiểm tra sáng mai");
        String csvText = new String(csv, StandardCharsets.UTF_8);
        assertThat(csvText).contains("ALT-001").contains("Vườn Chuối A1").contains("Trần B");

        byte[] xlsx = workOrderExportService.exportXlsx(List.of(alertResp), "Trần B", "Kiểm tra sáng mai");
        try (XSSFWorkbook wb = new XSSFWorkbook(new ByteArrayInputStream(xlsx))) {
            assertThat(wb.getSheetAt(0).getRow(6).getCell(1).getStringCellValue()).isEqualTo("ALT-001");
            assertThat(wb.getSheetAt(0).getRow(6).getCell(2).getStringCellValue()).isEqualTo("Vườn Chuối A1");
        }
    }
}
