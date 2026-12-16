package com.agriscan.service;

import com.agriscan.exception.BadRequestException;
import com.agriscan.exception.ResourceNotFoundException;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.springframework.core.io.Resource;
import org.springframework.mock.web.MockMultipartFile;

import java.nio.file.Files;
import java.nio.file.Path;
import java.util.UUID;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class StorageServiceTest {

    @TempDir
    Path tempDir;

    private final FileMagicValidator magicValidator = new FileMagicValidator();

    private static byte[] validTiffBytes() {
        return new byte[]{0x49, 0x49, 0x2A, 0x00, 0x08, 0x00, 0x00, 0x00};
    }

    private static byte[] validPngBytes() {
        return new byte[]{(byte) 0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A, 0x00};
    }

    @Test
    void storeSurveyFile_ignoresClientPathAndStoresUnderServerControlledPath() {
        StorageService storageService = new StorageService(tempDir.toString(), magicValidator);
        UUID plotId = UUID.randomUUID();
        UUID surveyId = UUID.randomUUID();
        MockMultipartFile file = new MockMultipartFile(
                "orthomosaic",
                "../../evil/client-name.tif",
                "image/tiff",
                validTiffBytes()
        );

        String storedPath = storageService.storeSurveyFile(plotId, surveyId, SurveyResultFileType.ORTHOMOSAIC, file);

        assertThat(storedPath).isEqualTo("plots/" + plotId + "/surveys/" + surveyId + "/orthomosaic.tif");
        Path expectedFile = tempDir.resolve("plots").resolve(plotId.toString())
                .resolve("surveys").resolve(surveyId.toString()).resolve("orthomosaic.tif");
        assertThat(Files.exists(expectedFile)).isTrue();

        Resource loaded = storageService.loadSurveyFileAsResource(plotId, surveyId, SurveyResultFileType.ORTHOMOSAIC);
        assertThat(loaded.exists()).isTrue();
    }

    @Test
    void storeSurveyFile_enforces10MbLimitOnStandardNonRasterFiles() {
        StorageService storageService = new StorageService(tempDir.toString(), magicValidator);
        UUID plotId = UUID.randomUUID();
        UUID surveyId = UUID.randomUUID();

        byte[] oversized = new byte[(int) StorageService.MAX_STANDARD_FILE_SIZE_BYTES + 128];
        System.arraycopy(validPngBytes(), 0, oversized, 0, validPngBytes().length);
        MockMultipartFile tooLargePng = new MockMultipartFile("ndviPreview", "big.png", "image/png", oversized);

        assertThatThrownBy(() -> storageService.storeSurveyFile(plotId, surveyId, SurveyResultFileType.NDVI_PREVIEW, tooLargePng))
                .isInstanceOf(BadRequestException.class)
                .hasMessageContaining("10MB");
    }

    @Test
    void storeSurveyFile_rejectsDisallowedExtensionSpoofedMagicAndEmptyFile() {
        StorageService storageService = new StorageService(tempDir.toString(), magicValidator);
        UUID plotId = UUID.randomUUID();
        UUID surveyId = UUID.randomUUID();

        MockMultipartFile exeFile = new MockMultipartFile("orthomosaic", "malware.exe", "application/octet-stream", new byte[]{'M', 'Z'});
        assertThatThrownBy(() -> storageService.storeSurveyFile(plotId, surveyId, SurveyResultFileType.ORTHOMOSAIC, exeFile))
                .isInstanceOf(BadRequestException.class);

        MockMultipartFile spoofedTiff = new MockMultipartFile("orthomosaic", "fake.tif", "image/tiff", new byte[]{'M', 'Z', 0x00, 0x00});
        assertThatThrownBy(() -> storageService.storeSurveyFile(plotId, surveyId, SurveyResultFileType.ORTHOMOSAIC, spoofedTiff))
                .isInstanceOf(BadRequestException.class);

        MockMultipartFile emptyFile = new MockMultipartFile("ndvi", "ndvi.tif", "image/tiff", new byte[0]);
        assertThatThrownBy(() -> storageService.storeSurveyFile(plotId, surveyId, SurveyResultFileType.NDVI, emptyFile))
                .isInstanceOf(BadRequestException.class);
    }

    @Test
    void loadSurveyFileAsResource_throwsWhenMissing() {
        StorageService storageService = new StorageService(tempDir.toString(), magicValidator);
        UUID plotId = UUID.randomUUID();
        UUID surveyId = UUID.randomUUID();

        assertThatThrownBy(() -> storageService.loadSurveyFileAsResource(plotId, surveyId, SurveyResultFileType.ALERTS))
                .isInstanceOf(ResourceNotFoundException.class);
    }
}
