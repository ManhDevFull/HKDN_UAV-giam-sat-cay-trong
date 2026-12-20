package com.agriscan.service;

import com.agriscan.dto.response.ProcessingResultUploadResponse;
import com.agriscan.dto.response.SurveyResultsResponse;
import com.agriscan.entity.*;
import com.agriscan.exception.BadRequestException;
import com.agriscan.exception.ConflictException;
import com.agriscan.exception.ImportValidationException;
import com.agriscan.mapper.GeoJsonMapper;
import com.agriscan.repository.AlertRepository;
import com.agriscan.repository.AnalysisUnitRepository;
import com.agriscan.repository.IndexValueRepository;
import com.agriscan.repository.SurveyRepository;
import com.fasterxml.jackson.databind.ObjectMapper;
import jakarta.persistence.EntityManager;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.api.io.TempDir;
import org.locationtech.jts.geom.Polygon;
import org.mockito.ArgumentCaptor;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.mock.web.MockMultipartFile;

import java.nio.charset.StandardCharsets;
import java.nio.file.Path;
import java.time.OffsetDateTime;
import java.util.List;
import java.util.Locale;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.anyList;
import static org.mockito.Mockito.*;

@ExtendWith(MockitoExtension.class)
class ProcessingResultServiceTest {

    @TempDir
    Path tempDir;

    @Mock
    private SurveyRepository surveyRepository;
    @Mock
    private AnalysisUnitRepository analysisUnitRepository;
    @Mock
    private IndexValueRepository indexValueRepository;
    @Mock
    private AlertRepository alertRepository;
    @Mock
    private EntityManager entityManager;

    private StorageService storageService;
    private ProcessingResultService service;
    private Plot plot;
    private Survey survey;

    private static byte[] validTiffBytes() {
        return new byte[]{0x49, 0x49, 0x2A, 0x00, 0x08, 0x00, 0x00, 0x00};
    }

    private static byte[] validPngBytes() {
        return new byte[]{(byte) 0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A, 0x00};
    }

    @BeforeEach
    void setUp() {
        ObjectMapper objectMapper = new ObjectMapper();
        FileMagicValidator fileMagicValidator = new FileMagicValidator();
        storageService = new StorageService(tempDir.toString(), fileMagicValidator);
        GeoJsonMapper geoJsonMapper = new GeoJsonMapper(objectMapper);
        TabularStatisticsParser tabularParser = new TabularStatisticsParser();
        service = new ProcessingResultService(
                surveyRepository,
                analysisUnitRepository,
                indexValueRepository,
                alertRepository,
                storageService,
                geoJsonMapper,
                tabularParser,
                objectMapper,
                entityManager
        );

        plot = Plot.builder()
                .id(UUID.randomUUID())
                .name("Vườn Lúa A")
                .cropType("Lúa ST25")
                .build();

        survey = Survey.builder()
                .id(UUID.randomUUID())
                .plot(plot)
                .surveyCode("SRV-2026-01")
                .startedAt(OffsetDateTime.now().minusHours(1))
                .processingStatus("PENDING")
                .build();
    }

    @Test
    void importProcessingResults_parsesGroupBOutputsAndMarksCompleted() {
        when(surveyRepository.findWithPlotById(survey.getId())).thenReturn(Optional.of(survey));
        when(indexValueRepository.existsBySurveyId(survey.getId())).thenReturn(false);
        when(alertRepository.existsBySurveyId(survey.getId())).thenReturn(false);
        when(analysisUnitRepository.findByPlotId(plot.getId())).thenReturn(List.of());
        when(analysisUnitRepository.save(any(AnalysisUnit.class))).thenAnswer(inv -> {
            AnalysisUnit u = inv.getArgument(0);
            u.setId(UUID.randomUUID());
            return u;
        });
        when(alertRepository.existsByAlertCode("ALT-001")).thenReturn(false);

        String gridJson = """
                {
                  "type": "FeatureCollection",
                  "features": [
                    {
                      "type": "Feature",
                      "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[106.76, 10.85], [106.761, 10.85], [106.761, 10.851], [106.76, 10.851], [106.76, 10.85]]]
                      },
                      "properties": {
                        "unit_code": "plot-A:1:1",
                        "center_point": {"type": "Point", "coordinates": [106.7605, 10.8505]},
                        "area_m2": 25.0
                      }
                    }
                  ]
                }
                """;
        String statsJson = """
                {
                  "survey_id": "SRV-2026-01",
                  "records": [
                    {
                      "unit_code": "plot-A:1:1",
                      "index_name": "NDVI",
                      "mean_ndvi": 0.28,
                      "median_ndvi": 0.27,
                      "std_ndvi": 0.04,
                      "min_ndvi": 0.15,
                      "max_ndvi": 0.41,
                      "vegetation_pixel_count": 320
                    }
                  ]
                }
                """;
        String alertsJson = """
                {
                  "type": "FeatureCollection",
                  "features": [
                    {
                      "type": "Feature",
                      "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[106.76, 10.85], [106.761, 10.85], [106.761, 10.851], [106.76, 10.851], [106.76, 10.85]]]
                      },
                      "properties": {
                        "alert_code": "ALT-001",
                        "unit_ids": ["plot-A:1:1"],
                        "index_name": "NDVI",
                        "observed_value": 0.28,
                        "reference_value": 0.45,
                        "anomaly_type": "absolute",
                        "severity": "high",
                        "priority_score": 88.5,
                        "status": "PENDING",
                        "reason": "Low NDVI screening alert"
                      }
                    }
                  ]
                }
                """;
        String reportJson = """
                {
                  "survey_id": "SRV-2026-01",
                  "status": "completed",
                  "warnings": ["Experimental threshold used"]
                }
                """;

        ProcessingResultService.UploadPayload payload = new ProcessingResultService.UploadPayload(
                new MockMultipartFile("orthomosaic", "orthomosaic.tif", "image/tiff", validTiffBytes()),
                new MockMultipartFile("ndvi", "ndvi.tif", "image/tiff", validTiffBytes()),
                null,
                new MockMultipartFile("ndviPreview", "ndvi_preview.png", "image/png", validPngBytes()),
                null,
                new MockMultipartFile("grid", "grid.geojson", "application/geo+json", gridJson.getBytes(StandardCharsets.UTF_8)),
                new MockMultipartFile("statistics", "statistics.json", "application/json", statsJson.getBytes(StandardCharsets.UTF_8)),
                new MockMultipartFile("alerts", "alerts.geojson", "application/geo+json", alertsJson.getBytes(StandardCharsets.UTF_8)),
                new MockMultipartFile("processingReport", "summary.json", "application/json", reportJson.getBytes(StandardCharsets.UTF_8)),
                false
        );

        ProcessingResultUploadResponse response = service.importProcessingResults(survey.getId(), payload);

        assertThat(response.processingStatus()).isEqualTo("COMPLETED");
        assertThat(response.analysisUnitsCreated()).isEqualTo(1);
        assertThat(response.indexValuesSaved()).isEqualTo(1);
        assertThat(response.alertsSaved()).isEqualTo(1);
        assertThat(response.filesSaved()).isEqualTo(7);
        assertThat(response.warnings()).containsExactly("Experimental threshold used");
        assertThat(survey.getOrthomosaicPath()).startsWith("plots/");
        verify(indexValueRepository).saveAll(anyList());
        verify(alertRepository).saveAll(anyList());
    }

    @Test
    void importProcessingResults_rollsBackWhenCsvHasRowError() {
        when(surveyRepository.findWithPlotById(survey.getId())).thenReturn(Optional.of(survey));
        when(indexValueRepository.existsBySurveyId(survey.getId())).thenReturn(false);
        when(alertRepository.existsBySurveyId(survey.getId())).thenReturn(false);

        String invalidCsv = """
                unit_code,index_name,mean_value,pixel_count
                plot-A:1:1,NDVI,0.55,100
                plot-A:1:2,NDVI,2.50,80
                """;

        ProcessingResultService.UploadPayload payload = new ProcessingResultService.UploadPayload(
                null, null, null, null, null,
                null,
                new MockMultipartFile("statistics", "statistics.csv", "text/csv", invalidCsv.getBytes(StandardCharsets.UTF_8)),
                null, null, false
        );

        assertThatThrownBy(() -> service.importProcessingResults(survey.getId(), payload))
                .isInstanceOf(ImportValidationException.class);
        verify(indexValueRepository, never()).saveAll(anyList());
        verify(surveyRepository, never()).save(any());
    }

    @Test
    void importProcessingResults_blocksDuplicateUnlessReplaceTrue() {
        survey.setProcessingStatus("COMPLETED");
        when(surveyRepository.findWithPlotById(survey.getId())).thenReturn(Optional.of(survey));

        ProcessingResultService.UploadPayload payload = new ProcessingResultService.UploadPayload(
                null, null, null, null, null, null, null, null,
                new MockMultipartFile("processingReport", "summary.json", "application/json", "{\"status\":\"completed\"}".getBytes(StandardCharsets.UTF_8)),
                false
        );

        assertThatThrownBy(() -> service.importProcessingResults(survey.getId(), payload))
                .isInstanceOf(ConflictException.class);
    }

    @Test
    void importProcessingResults_rejectsEmptyPayload() {
        when(surveyRepository.findWithPlotById(survey.getId())).thenReturn(Optional.of(survey));

        ProcessingResultService.UploadPayload emptyPayload = new ProcessingResultService.UploadPayload(
                null, null, null, null, null, null, null, null, null, false
        );

        assertThatThrownBy(() -> service.importProcessingResults(survey.getId(), emptyPayload))
                .isInstanceOf(BadRequestException.class);
    }

    @Test
    @SuppressWarnings("unchecked")
    void importProcessingResults_scopesCollidingDemoAlertCodeFromForeignPackage() {
        when(surveyRepository.findWithPlotById(survey.getId())).thenReturn(Optional.of(survey));
        when(indexValueRepository.existsBySurveyId(survey.getId())).thenReturn(false);
        when(alertRepository.existsBySurveyId(survey.getId())).thenReturn(false);
        when(analysisUnitRepository.findByPlotId(plot.getId())).thenReturn(List.of());
        when(analysisUnitRepository.save(any(AnalysisUnit.class))).thenAnswer(inv -> {
            AnalysisUnit u = inv.getArgument(0);
            u.setId(UUID.randomUUID());
            return u;
        });

        String expectedScopedCode = "ALT-demo-001-" + survey.getId().toString().substring(0, 8).toUpperCase(Locale.ROOT);
        when(alertRepository.existsByAlertCode("ALT-demo-001")).thenReturn(true);
        when(alertRepository.existsByAlertCode(expectedScopedCode)).thenReturn(false);

        String gridJson = """
                {
                  "type": "FeatureCollection",
                  "features": [
                    {
                      "type": "Feature",
                      "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[106.76, 10.85], [106.761, 10.85], [106.761, 10.851], [106.76, 10.851], [106.76, 10.85]]]
                      },
                      "properties": {
                        "unit_code": "demo-plot:1:1"
                      }
                    }
                  ]
                }
                """;
        String alertsJson = """
                {
                  "type": "FeatureCollection",
                  "features": [
                    {
                      "type": "Feature",
                      "geometry": {
                        "type": "Polygon",
                        "coordinates": [[[106.76, 10.85], [106.761, 10.85], [106.761, 10.851], [106.76, 10.851], [106.76, 10.85]]]
                      },
                      "properties": {
                        "alert_code": "ALT-demo-001",
                        "survey_id": "demo-survey",
                        "unit_ids": ["demo-plot:1:1"],
                        "index_name": "NDVI",
                        "observed_value": 0.12,
                        "reference_value": 0.54,
                        "anomaly_type": "absolute",
                        "severity": "high",
                        "priority_score": 92.0,
                        "status": "PENDING"
                      }
                    }
                  ]
                }
                """;

        ProcessingResultService.UploadPayload payload = new ProcessingResultService.UploadPayload(
                null, null, null, null,
                null,
                new MockMultipartFile("grid", "grid.geojson", "application/geo+json", gridJson.getBytes(StandardCharsets.UTF_8)),
                null,
                new MockMultipartFile("alerts", "alerts.geojson", "application/geo+json", alertsJson.getBytes(StandardCharsets.UTF_8)),
                null, false
        );

        ProcessingResultUploadResponse response = service.importProcessingResults(survey.getId(), payload);

        ArgumentCaptor<List<Alert>> captor = ArgumentCaptor.forClass(List.class);
        verify(alertRepository).saveAll(captor.capture());
        assertThat(captor.getValue()).hasSize(1);
        assertThat(captor.getValue().get(0).getAlertCode()).isEqualTo(expectedScopedCode);
        assertThat(response.warnings()).anyMatch(w -> w.contains("Scoped reused alert_code"));
    }

    @Test
    void getSurveyResults_computesOrthomosaicBoundsAndDetectsSyntheticDemo() throws Exception {
        ObjectMapper mapper = new ObjectMapper();
        GeoJsonMapper geoMapper = new GeoJsonMapper(mapper);
        Polygon unitPolygon = geoMapper.toPolygon(mapper.readTree("""
                {
                  "type": "Polygon",
                  "coordinates": [[[106.76, 10.85], [106.762, 10.85], [106.762, 10.853], [106.76, 10.853], [106.76, 10.85]]]
                }
                """));

        AnalysisUnit unit = AnalysisUnit.builder()
                .id(UUID.randomUUID())
                .plot(plot)
                .unitCode("demo-plot:1:1")
                .geometry(unitPolygon)
                .build();
        IndexValue iv = IndexValue.builder()
                .id(UUID.randomUUID())
                .survey(survey)
                .unit(unit)
                .indexName("NDVI")
                .meanValue(0.32)
                .pixelCount(100)
                .build();

        String demoSummary = """
                {
                  "survey_id": "demo-survey",
                  "status": "completed",
                  "analysis_eligibility": {
                    "eligible": false,
                    "synthetic": true
                  }
                }
                """;
        String reportPath = storageService.storeSurveyFile(
                plot.getId(),
                survey.getId(),
                SurveyResultFileType.PROCESSING_REPORT,
                new MockMultipartFile("processingReport", "summary.json", "application/json", demoSummary.getBytes(StandardCharsets.UTF_8))
        );
        survey.setMetadataPath(reportPath);
        survey.setProcessingStatus("COMPLETED");

        when(surveyRepository.findWithPlotById(survey.getId())).thenReturn(Optional.of(survey));
        when(indexValueRepository.findBySurveyId(survey.getId())).thenReturn(List.of(iv));
        when(alertRepository.countBySurveyId(survey.getId())).thenReturn(1L);

        SurveyResultsResponse results = service.getSurveyResults(survey.getId());

        assertThat(results.syntheticDemo()).isTrue();
        assertThat(results.orthomosaicBounds()).isNotNull().hasSize(2);
        assertThat(results.orthomosaicBounds().get(0)).containsExactly(10.85, 106.76);
        assertThat(results.orthomosaicBounds().get(1)).containsExactly(10.853, 106.762);
    }
}
