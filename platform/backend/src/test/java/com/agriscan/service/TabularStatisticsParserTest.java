package com.agriscan.service;

import com.agriscan.exception.ImportValidationException;
import org.apache.poi.ss.usermodel.Row;
import org.apache.poi.xssf.usermodel.XSSFWorkbook;
import org.junit.jupiter.api.Test;
import org.springframework.mock.web.MockMultipartFile;

import java.io.ByteArrayOutputStream;
import java.nio.charset.StandardCharsets;
import java.util.List;

import static org.assertj.core.api.Assertions.assertThat;
import static org.assertj.core.api.Assertions.assertThatThrownBy;

class TabularStatisticsParserTest {

    private final TabularStatisticsParser parser = new TabularStatisticsParser();

    @Test
    void parseXlsx_readsValidWorkbook() throws Exception {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        try (XSSFWorkbook wb = new XSSFWorkbook()) {
            var sheet = wb.createSheet("statistics");
            Row header = sheet.createRow(0);
            header.createCell(0).setCellValue("unit_code");
            header.createCell(1).setCellValue("index_name");
            header.createCell(2).setCellValue("mean_value");
            header.createCell(3).setCellValue("pixel_count");

            Row row1 = sheet.createRow(1);
            row1.createCell(0).setCellValue("plot-A:1:1");
            row1.createCell(1).setCellValue("NDVI");
            row1.createCell(2).setCellValue(0.64);
            row1.createCell(3).setCellValue(450);

            wb.write(out);
        }

        MockMultipartFile xlsx = new MockMultipartFile(
                "statistics",
                "statistics.xlsx",
                "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
                out.toByteArray()
        );

        List<TabularStatisticsParser.ParsedTabularStat> parsed = parser.parse(xlsx, ".xlsx");
        assertThat(parsed).hasSize(1);
        assertThat(parsed.get(0).unitCode()).isEqualTo("plot-A:1:1");
        assertThat(parsed.get(0).meanValue()).isEqualTo(0.64);
        assertThat(parsed.get(0).pixelCount()).isEqualTo(450);
    }

    @Test
    void parseCsv_collectsAllRowErrorsAndThrows422ImportValidationException() {
        String badCsv = """
                unit_code,index_name,mean_value,pixel_count
                plot-A:1:1,NDVI,0.55,100
                ,NDVI,1.75,-5
                plot-A:1:2,NDVI,not_a_number,20
                """;
        MockMultipartFile csv = new MockMultipartFile(
                "statistics",
                "statistics.csv",
                "text/csv",
                badCsv.getBytes(StandardCharsets.UTF_8)
        );

        assertThatThrownBy(() -> parser.parse(csv, ".csv"))
                .isInstanceOf(ImportValidationException.class)
                .satisfies(ex -> {
                    ImportValidationException ive = (ImportValidationException) ex;
                    assertThat(ive.getRowErrors()).hasSize(4);
                    assertThat(ive.getRowErrors().get(0).rowNumber()).isEqualTo(3);
                    assertThat(ive.getRowErrors().get(3).rowNumber()).isEqualTo(4);
                });
    }
}
