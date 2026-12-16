package com.agriscan.service;

import com.agriscan.dto.request.AlertStatusUpdateRequest;
import com.agriscan.dto.response.AlertResponse;
import com.agriscan.entity.Alert;
import com.agriscan.entity.AnalysisUnit;
import com.agriscan.entity.Plot;
import com.agriscan.entity.Survey;
import com.agriscan.exception.BadRequestException;
import com.agriscan.mapper.GeoJsonMapper;
import com.agriscan.repository.AlertRepository;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.locationtech.jts.geom.Polygon;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.PageImpl;
import org.springframework.data.domain.PageRequest;

import java.time.OffsetDateTime;
import java.util.List;
import java.util.Optional;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;
import static org.assertj.core.api.Assertions.within;
import static org.mockito.ArgumentMatchers.any;
import static org.mockito.ArgumentMatchers.eq;
import static org.mockito.Mockito.when;

@ExtendWith(MockitoExtension.class)
class AlertServiceTest {

    @Mock
    private AlertRepository alertRepository;

    private GeoJsonMapper geoJsonMapper;
    private AlertService alertService;
    private Alert sampleAlert;

    @BeforeEach
    void setUp() throws Exception {
        ObjectMapper objectMapper = new ObjectMapper();
        geoJsonMapper = new GeoJsonMapper(objectMapper);
        alertService = new AlertService(alertRepository, geoJsonMapper);

        Plot plot = Plot.builder()
                .id(UUID.randomUUID())
                .name("Vườn Chuối A1")
                .cropType("Chuối")
                .build();

        Survey survey = Survey.builder()
                .id(UUID.randomUUID())
                .plot(plot)
                .surveyCode("SRV-2026-01")
                .startedAt(OffsetDateTime.now())
                .build();

        Polygon polygon = geoJsonMapper.toPolygon(objectMapper.readTree("""
                {
                  "type": "Polygon",
                  "coordinates": [[[106.76, 10.85], [106.762, 10.85], [106.762, 10.852], [106.76, 10.852], [106.76, 10.85]]]
                }
                """));

        AnalysisUnit unit = AnalysisUnit.builder()
                .id(UUID.randomUUID())
                .plot(plot)
                .unitCode("plot-a1:1:1")
                .geometry(polygon)
                .build();

        sampleAlert = Alert.builder()
                .id(UUID.randomUUID())
                .survey(survey)
                .unit(unit)
                .alertCode("ALT-001")
                .anomalyType("absolute")
                .indexName("NDVI")
                .observedValue(0.24)
                .referenceValue(0.55)
                .severity("high")
                .priorityScore(91.5)
                .geometry(polygon)
                .status("PENDING")
                .reason("Low NDVI detected")
                .createdAt(OffsetDateTime.now())
                .build();
    }

    @Test
    void getAlerts_normalizesFiltersAndComputesCenterAndBounds() {
        PageRequest pageable = PageRequest.of(0, 20);
        when(alertRepository.findFiltered(eq(null), eq(null), eq("PENDING"), eq("high"), eq(pageable)))
                .thenReturn(new PageImpl<>(List.of(sampleAlert)));

        Page<AlertResponse> page = alertService.getAlerts(null, null, "pending", "HIGH", pageable);

        assertThat(page.getContent()).hasSize(1);
        AlertResponse item = page.getContent().get(0);
        assertThat(item.alertCode()).isEqualTo("ALT-001");
        assertThat(item.center()).hasSize(2);
        assertThat(item.center().get(0)).isCloseTo(10.851, within(1e-6));
        assertThat(item.center().get(1)).isCloseTo(106.761, within(1e-6));
        assertThat(item.bounds()).hasSize(2);
        assertThat(item.bounds().get(0)).containsExactly(10.85, 106.76);
        assertThat(item.bounds().get(1)).containsExactly(10.852, 106.762);
    }

    @Test
    void updateAlertStatus_updatesAndReturnsNormalizedStatus() {
        when(alertRepository.findWithDetailsById(sampleAlert.getId())).thenReturn(Optional.of(sampleAlert));
        when(alertRepository.save(any(Alert.class))).thenAnswer(inv -> inv.getArgument(0));

        AlertResponse updated = alertService.updateAlertStatus(
                sampleAlert.getId(),
                new AlertStatusUpdateRequest("verified")
        );

        assertThat(updated.status()).isEqualTo("VERIFIED");
    }

    @Test
    void updateAlertStatus_rejectsUnsupportedStatus() {
        when(alertRepository.findWithDetailsById(sampleAlert.getId())).thenReturn(Optional.of(sampleAlert));

        assertThatThrownBy(() -> alertService.updateAlertStatus(
                sampleAlert.getId(),
                new AlertStatusUpdateRequest("UNKNOWN_STATE")
        )).isInstanceOf(BadRequestException.class);
    }
}
