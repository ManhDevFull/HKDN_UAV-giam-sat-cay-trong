package com.agriscan.service;

import com.agriscan.dto.response.AlertResponse;
import lombok.RequiredArgsConstructor;
import org.apache.poi.ss.usermodel.*;
import org.apache.poi.ss.util.CellRangeAddress;
import org.apache.poi.xssf.usermodel.XSSFWorkbook;
import org.springframework.data.domain.PageRequest;
import org.springframework.data.domain.Sort;
import org.springframework.stereotype.Service;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.List;
import java.util.Set;
import java.util.UUID;

@Service
@RequiredArgsConstructor
public class WorkOrderExportService {

    private static final DateTimeFormatter DATE_TIME_FMT = DateTimeFormatter.ofPattern("dd/MM/yyyy HH:mm");

    private static final String[] HEADERS = {
            "STT",
            "Mã cảnh báo",
            "Vùng trồng (Plot)",
            "Đợt khảo sát",
            "Ô lưới",
            "Vĩ độ (Lat)",
            "Kinh độ (Lon)",
            "Chỉ số",
            "Giá trị đo",
            "Ngưỡng chuẩn",
            "Mức độ",
            "Điểm ưu tiên",
            "Trạng thái hiện tại",
            "Lý do cảnh báo",
            "Người kiểm tra",
            "Thời gian kiểm tra",
            "Kết luận thực địa",
            "Ghi chú thực địa"
    };

    private final AlertService alertService;

    public List<AlertResponse> resolveAlertsForExport(
            List<UUID> alertIds,
            UUID surveyId,
            UUID plotId,
            String status,
            String severity
    ) {
        if (alertIds != null && !alertIds.isEmpty()) {
            Set<UUID> idSet = Set.copyOf(alertIds);
            return alertIds.stream()
                    .distinct()
                    .filter(idSet::contains)
                    .map(alertService::getAlertById)
                    .toList();
        }
        return alertService.getAlerts(
                surveyId,
                plotId,
                status,
                severity,
                PageRequest.of(0, 500, Sort.by(Sort.Direction.DESC, "priorityScore"))
        ).getContent();
    }

    public byte[] exportCsv(List<AlertResponse> alerts, String assignee, String note) {
        StringBuilder sb = new StringBuilder();
        // UTF-8 BOM so Microsoft Excel renders Vietnamese diacritics properly
        sb.append('\uFEFF');
        sb.append("PHIẾU GIAO VIỆC XÁC MINH THỰC ĐỊA - AGRISCAN\n");
        sb.append("Ngày xuất,").append(csvEscape(LocalDateTime.now().format(DATE_TIME_FMT))).append('\n');
        sb.append("Người phụ trách,").append(csvEscape(assignee != null ? assignee : "")).append('\n');
        sb.append("Số lượng cảnh báo,").append(alerts.size()).append('\n');
        if (note != null && !note.isBlank()) {
            sb.append("Yêu cầu chung,").append(csvEscape(note)).append('\n');
        }
        sb.append('\n');

        for (int i = 0; i < HEADERS.length; i++) {
            if (i > 0) sb.append(',');
            sb.append(csvEscape(HEADERS[i]));
        }
        sb.append('\n');

        for (int i = 0; i < alerts.size(); i++) {
            AlertResponse a = alerts.get(i);
            String lat = a.center() != null && a.center().size() >= 2 ? String.format("%.6f", a.center().get(0)) : "";
            String lon = a.center() != null && a.center().size() >= 2 ? String.format("%.6f", a.center().get(1)) : "";

            String[] row = {
                    String.valueOf(i + 1),
                    a.alertCode(),
                    a.plotName(),
                    a.surveyCode(),
                    a.unitCode(),
                    lat,
                    lon,
                    a.indexName(),
                    a.observedValue() != null ? String.format("%.4f", a.observedValue()) : "",
                    a.referenceValue() != null ? String.format("%.4f", a.referenceValue()) : "",
                    a.severity() != null ? a.severity().toUpperCase() : "",
                    a.priorityScore() != null ? String.format("%.1f", a.priorityScore()) : "",
                    a.status(),
                    a.reason() != null ? a.reason() : "",
                    assignee != null ? assignee : "",
                    "",
                    "",
                    ""
            };
            for (int j = 0; j < row.length; j++) {
                if (j > 0) sb.append(',');
                sb.append(csvEscape(row[j]));
            }
            sb.append('\n');
        }

        return sb.toString().getBytes(StandardCharsets.UTF_8);
    }

    public byte[] exportXlsx(List<AlertResponse> alerts, String assignee, String note) {
        try (XSSFWorkbook workbook = new XSSFWorkbook();
             ByteArrayOutputStream out = new ByteArrayOutputStream()) {

            Sheet sheet = workbook.createSheet("Phieu giao viec");

            // Styles
            Font titleFont = workbook.createFont();
            titleFont.setBold(true);
            titleFont.setFontHeightInPoints((short) 14);
            titleFont.setColor(IndexedColors.WHITE.getIndex());

            CellStyle titleStyle = workbook.createCellStyle();
            titleStyle.setFont(titleFont);
            titleStyle.setFillForegroundColor(IndexedColors.DARK_GREEN.getIndex());
            titleStyle.setFillPattern(FillPatternType.SOLID_FOREGROUND);
            titleStyle.setAlignment(HorizontalAlignment.CENTER);
            titleStyle.setVerticalAlignment(VerticalAlignment.CENTER);

            Font headerFont = workbook.createFont();
            headerFont.setBold(true);
            headerFont.setColor(IndexedColors.WHITE.getIndex());

            CellStyle headerStyle = workbook.createCellStyle();
            headerStyle.setFont(headerFont);
            headerStyle.setFillForegroundColor(IndexedColors.GREEN.getIndex());
            headerStyle.setFillPattern(FillPatternType.SOLID_FOREGROUND);
            headerStyle.setAlignment(HorizontalAlignment.CENTER);
            headerStyle.setVerticalAlignment(VerticalAlignment.CENTER);
            headerStyle.setWrapText(true);
            setBorders(headerStyle);

            CellStyle cellStyle = workbook.createCellStyle();
            cellStyle.setVerticalAlignment(VerticalAlignment.CENTER);
            cellStyle.setWrapText(true);
            setBorders(cellStyle);

            CellStyle metaLabelStyle = workbook.createCellStyle();
            Font boldFont = workbook.createFont();
            boldFont.setBold(true);
            metaLabelStyle.setFont(boldFont);

            // Title row
            Row titleRow = sheet.createRow(0);
            titleRow.setHeightInPoints(28);
            Cell titleCell = titleRow.createCell(0);
            titleCell.setCellValue("PHIẾU GIAO VIỆC XÁC MINH THỰC ĐỊA — AGRISCAN");
            titleCell.setCellStyle(titleStyle);
            sheet.addMergedRegion(new CellRangeAddress(0, 0, 0, HEADERS.length - 1));

            // Metadata rows
            Row meta1 = sheet.createRow(2);
            Cell cDateLabel = meta1.createCell(0);
            cDateLabel.setCellValue("Ngày xuất:");
            cDateLabel.setCellStyle(metaLabelStyle);
            meta1.createCell(1).setCellValue(LocalDateTime.now().format(DATE_TIME_FMT));

            Cell cCountLabel = meta1.createCell(3);
            cCountLabel.setCellValue("Số cảnh báo:");
            cCountLabel.setCellStyle(metaLabelStyle);
            meta1.createCell(4).setCellValue(alerts.size());

            Row meta2 = sheet.createRow(3);
            Cell cAssigneeLabel = meta2.createCell(0);
            cAssigneeLabel.setCellValue("Người phụ trách:");
            cAssigneeLabel.setCellStyle(metaLabelStyle);
            meta2.createCell(1).setCellValue(assignee != null ? assignee : "");

            Cell cNoteLabel = meta2.createCell(3);
            cNoteLabel.setCellValue("Yêu cầu chung:");
            cNoteLabel.setCellStyle(metaLabelStyle);
            meta2.createCell(4).setCellValue(note != null ? note : "");

            // Header row
            int headerRowIdx = 5;
            Row headerRow = sheet.createRow(headerRowIdx);
            headerRow.setHeightInPoints(28);
            for (int i = 0; i < HEADERS.length; i++) {
                Cell cell = headerRow.createCell(i);
                cell.setCellValue(HEADERS[i]);
                cell.setCellStyle(headerStyle);
            }

            // Data rows
            for (int i = 0; i < alerts.size(); i++) {
                AlertResponse a = alerts.get(i);
                Row row = sheet.createRow(headerRowIdx + 1 + i);
                String lat = a.center() != null && a.center().size() >= 2 ? String.format("%.6f", a.center().get(0)) : "";
                String lon = a.center() != null && a.center().size() >= 2 ? String.format("%.6f", a.center().get(1)) : "";

                String[] values = {
                        String.valueOf(i + 1),
                        a.alertCode(),
                        a.plotName(),
                        a.surveyCode(),
                        a.unitCode(),
                        lat,
                        lon,
                        a.indexName(),
                        a.observedValue() != null ? String.format("%.4f", a.observedValue()) : "",
                        a.referenceValue() != null ? String.format("%.4f", a.referenceValue()) : "",
                        a.severity() != null ? a.severity().toUpperCase() : "",
                        a.priorityScore() != null ? String.format("%.1f", a.priorityScore()) : "",
                        a.status(),
                        a.reason() != null ? a.reason() : "",
                        assignee != null ? assignee : "",
                        "",
                        "",
                        ""
                };

                for (int j = 0; j < values.length; j++) {
                    Cell cell = row.createCell(j);
                    cell.setCellValue(values[j] != null ? values[j] : "");
                    cell.setCellStyle(cellStyle);
                }
            }

            // Set sensible column widths (autoSizeColumn can fail without AWT fonts in slim containers)
            int[] colWidths = {6, 20, 22, 18, 22, 13, 13, 10, 12, 12, 11, 12, 14, 34, 20, 18, 22, 30};
            for (int i = 0; i < colWidths.length; i++) {
                sheet.setColumnWidth(i, colWidths[i] * 256);
            }

            workbook.write(out);
            return out.toByteArray();
        } catch (IOException ex) {
            throw new IllegalStateException("Failed to generate XLSX work order", ex);
        }
    }

    private void setBorders(CellStyle style) {
        style.setBorderTop(BorderStyle.THIN);
        style.setBorderBottom(BorderStyle.THIN);
        style.setBorderLeft(BorderStyle.THIN);
        style.setBorderRight(BorderStyle.THIN);
    }

    private String csvEscape(String value) {
        if (value == null) return "";
        if (value.contains(",") || value.contains("\"") || value.contains("\n") || value.contains("\r")) {
            return "\"" + value.replace("\"", "\"\"") + "\"";
        }
        return value;
    }
}
