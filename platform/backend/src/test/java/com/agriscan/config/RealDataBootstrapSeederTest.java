package com.agriscan.config;

import com.agriscan.entity.Plot;
import com.agriscan.entity.Survey;
import com.agriscan.repository.PlotRepository;
import com.agriscan.repository.SurveyRepository;
import com.agriscan.service.PlotService;
import com.agriscan.service.ProcessingResultService;
import com.agriscan.service.StorageService;
import com.agriscan.service.SurveyResultFileType;
import com.agriscan.service.SurveyService;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.junit.jupiter.api.BeforeEach;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.extension.ExtendWith;
import org.junit.jupiter.api.io.TempDir;
import org.mockito.Mock;
import org.mockito.junit.jupiter.MockitoExtension;
import org.springframework.boot.DefaultApplicationArguments;
import org.springframework.test.util.ReflectionTestUtils;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.Optional;
import java.util.UUID;

import static org.mockito.ArgumentMatchers.any;
import static org.mockito.Mockito.*;

@ExtendWith(MockitoExtension.class)
class RealDataBootstrapSeederTest {

    @TempDir
    Path tempDir;

    @Mock
    private PlotRepository plotRepository;
    @Mock
    private SurveyRepository surveyRepository;
    @Mock
    private PlotService plotService;
    @Mock
    private SurveyService surveyService;
    @Mock
    private ProcessingResultService processingResultService;
    @Mock
    private StorageService storageService;

    private RealDataBootstrapSeeder seeder;

    @BeforeEach
    void setUp() {
        seeder = new RealDataBootstrapSeeder(
                plotRepository,
                surveyRepository,
                plotService,
                surveyService,
                processingResultService,
                storageService,
                new ObjectMapper()
        );
    }

    @Test
    void run_skipsSeedingWhenDatabaseAlreadyHasPlotsAndRestoresMissingStorageOnly() throws Exception {
        Path pkg = tempDir.resolve("bo2_lagai");
        Files.createDirectories(pkg.resolve("maps"));
        Files.createDirectories(pkg.resolve("alerts"));
        Files.writeString(pkg.resolve("summary.json"), "{\"status\":\"completed\"}");
        Files.write(pkg.resolve("maps/ortho_preview.png"), new byte[]{1, 2, 3});

        ReflectionTestUtils.setField(seeder, "seedDir", tempDir.toString());

        UUID plotId = UUID.randomUUID();
        UUID surveyId = UUID.randomUUID();
        Survey existingSurvey = Survey.builder()
                .id(surveyId)
                .plot(Plot.builder().id(plotId).name("Plot").build())
                .surveyCode("survey_2026-12-18_lagai_bo2")
                .build();

        when(plotRepository.count()).thenReturn(2L);
        when(surveyRepository.findWithPlotBySurveyCode("survey_2026-12-18_lagai_bo2"))
                .thenReturn(Optional.of(existingSurvey));
        when(surveyRepository.findWithPlotBySurveyCode("survey_2026-12-19_lagai_bo3"))
                .thenReturn(Optional.empty());
        when(surveyRepository.findWithPlotBySurveyCode("survey_2026-12-19_saidat_bo4"))
                .thenReturn(Optional.empty());

        // ortho_preview is already present; processing_report is missing and should be restored
        when(storageService.findSurveyFilePath(plotId, surveyId, SurveyResultFileType.ORTHO_PREVIEW))
                .thenReturn(Optional.of(pkg.resolve("maps/ortho_preview.png")));
        when(storageService.findSurveyFilePath(plotId, surveyId, SurveyResultFileType.PROCESSING_REPORT))
                .thenReturn(Optional.empty());

        seeder.run(new DefaultApplicationArguments());

        verify(plotService, never()).createPlot(any());
        verify(surveyService, never()).createSurvey(any());
        verify(storageService, never()).storeSurveyFile(eq(plotId), eq(surveyId), eq(SurveyResultFileType.ORTHO_PREVIEW), any());
        verify(storageService).storeSurveyFile(eq(plotId), eq(surveyId), eq(SurveyResultFileType.PROCESSING_REPORT), any());
    }
}
