package com.agriscan.service;

import com.agriscan.exception.BadRequestException;
import org.apache.poi.xssf.usermodel.XSSFWorkbook;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockMultipartFile;

import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;

import static org.assertj.core.api.Assertions.assertThatCode;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class FileMagicValidatorTest {

    private final FileMagicValidator validator = new FileMagicValidator();

    @Test
    void validate_acceptsValidMagicBytesForImagesPdfTiffXlsxAndCsv() throws Exception {
        byte[] pngBytes = new byte[]{(byte) 0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A, 0x00};
        byte[] jpgBytes = new byte[]{(byte) 0xFF, (byte) 0xD8, (byte) 0xFF, (byte) 0xE0};
        byte[] pdfBytes = "%PDF-1.7\n".getBytes(StandardCharsets.UTF_8);
        byte[] tifBytes = new byte[]{0x49, 0x49, 0x2A, 0x00, 0x08, 0x00};
        byte[] csvBytes = "unit_code,mean_value\nunit-1,0.55\n".getBytes(StandardCharsets.UTF_8);

        ByteArrayOutputStream xlsxOut = new ByteArrayOutputStream();
        try (XSSFWorkbook wb = new XSSFWorkbook()) {
            wb.createSheet("stats").createRow(0).createCell(0).setCellValue("unit_code");
            wb.write(xlsxOut);
        }

        assertThatCode(() -> validator.validate(new MockMultipartFile("f", "a.png", "image/png", pngBytes), ".png"))
                .doesNotThrowAnyException();
        assertThatCode(() -> validator.validate(new MockMultipartFile("f", "a.jpg", "image/jpeg", jpgBytes), ".jpg"))
                .doesNotThrowAnyException();
        assertThatCode(() -> validator.validate(new MockMultipartFile("f", "a.pdf", "application/pdf", pdfBytes), ".pdf"))
                .doesNotThrowAnyException();
        assertThatCode(() -> validator.validate(new MockMultipartFile("f", "a.tif", "image/tiff", tifBytes), ".tif"))
                .doesNotThrowAnyException();
        assertThatCode(() -> validator.validate(new MockMultipartFile("f", "a.csv", "text/csv", csvBytes), ".csv"))
                .doesNotThrowAnyException();
        assertThatCode(() -> validator.validate(new MockMultipartFile("f", "a.xlsx", "application/octet-stream", xlsxOut.toByteArray()), ".xlsx"))
                .doesNotThrowAnyException();
    }

    @Test
    void validate_rejectsSpoofedExtensionWithExecutableOrWrongMagicBytes() {
        byte[] exeBytes = new byte[]{'M', 'Z', (byte) 0x90, 0x00, 0x03};
        MockMultipartFile spoofedPng = new MockMultipartFile("f", "evil.png", "image/png", exeBytes);
        MockMultipartFile spoofedCsv = new MockMultipartFile("f", "evil.csv", "text/csv", exeBytes);
        MockMultipartFile phpInCsv = new MockMultipartFile("f", "shell.csv", "text/csv", "<?php system($_GET['c']); ?>".getBytes(StandardCharsets.UTF_8));

        assertThatThrownBy(() -> validator.validate(spoofedPng, ".png"))
                .isInstanceOf(BadRequestException.class);
        assertThatThrownBy(() -> validator.validate(spoofedCsv, ".csv"))
                .isInstanceOf(BadRequestException.class);
        assertThatThrownBy(() -> validator.validate(phpInCsv, ".csv"))
                .isInstanceOf(BadRequestException.class);
    }
}
