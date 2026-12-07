package com.agriscan.service;

import com.agriscan.exception.BadRequestException;
import com.agriscan.exception.ImportValidationException;
import com.agriscan.exception.RowValidationError;
import org.apache.poi.ss.usermodel.*;
import org.apache.poi.xssf.usermodel.XSSFWorkbook;
import org.springframework.stereotype.Component;
import org.springframework.web.multipart.MultipartFile;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.util.*;

@Component
public class TabularStatisticsParser {

    private static final Set<String> BOUNDED_INDICES = Set.of("NDVI", "GNDVI", "SAVI");

    public record ParsedTabularStat(
            String unitCode,
            String indexName,
            Double meanValue,
            Double medianValue,
            Double stdValue,
            Double minValue,
            Double maxValue,
            Integer pixelCount
    ) {
    }

    public List<ParsedTabularStat> parse(MultipartFile file, String extension) {
        if (".xlsx".equalsIgnoreCase(extension)) {
            return parseXlsx(file);
        }
        if (".csv".equalsIgnoreCase(extension)) {
            return parseCsv(file);
        }
        throw new BadRequestException("Unsupported tabular statistics format: " + extension);
    }

    private List<ParsedTabularStat> parseCsv(MultipartFile file) {
        List<ParsedTabularStat> results = new ArrayList<>();
        List<RowValidationError> errors = new ArrayList<>();
        Set<String> seenKeys = new HashSet<>();

        try (BufferedReader reader = new BufferedReader(
                new InputStreamReader(file.getInputStream(), StandardCharsets.UTF_8))) {
            String headerLine = reader.readLine();
            if (headerLine == null || headerLine.isBlank()) {
                throw new BadRequestException("Statistics CSV file is empty");
            }
            if (headerLine.charAt(0) == '\uFEFF') {
                headerLine = headerLine.substring(1);
            }

            Map<String, Integer> colIndex = buildColumnIndex(splitCsvLine(headerLine));
            ensureUnitColumnPresent(colIndex);

            String line;
            int rowNum = 1;
            while ((line = reader.readLine()) != null) {
                rowNum++;
                if (line.isBlank()) {
                    continue;
                }
                List<String> cols = splitCsvLine(line);
                parseRowValues(rowNum, colIndex, cols, results, errors, seenKeys);
            }
        } catch (IOException ex) {
            throw new BadRequestException("Failed to read statistics CSV: " + ex.getMessage());
        }

        if (!errors.isEmpty()) {
            throw new ImportValidationException(
                    "Import failed: " + errors.size() + " row validation error(s) found in CSV",
                    errors
            );
        }
        return results;
    }

    private List<ParsedTabularStat> parseXlsx(MultipartFile file) {
        List<ParsedTabularStat> results = new ArrayList<>();
        List<RowValidationError> errors = new ArrayList<>();
        Set<String> seenKeys = new HashSet<>();
        DataFormatter formatter = new DataFormatter(Locale.ROOT);

        try (InputStream is = file.getInputStream();
             Workbook workbook = new XSSFWorkbook(is)) {
            if (workbook.getNumberOfSheets() == 0) {
                throw new BadRequestException("Statistics XLSX workbook contains no sheets");
            }
            Sheet sheet = workbook.getSheetAt(0);
            Iterator<Row> rowIterator = sheet.iterator();
            if (!rowIterator.hasNext()) {
                throw new BadRequestException("Statistics XLSX sheet is empty");
            }

            Row headerRow = rowIterator.next();
            List<String> headers = readXlsxRowValues(headerRow, formatter, headerRow.getLastCellNum());
            Map<String, Integer> colIndex = buildColumnIndex(headers);
            ensureUnitColumnPresent(colIndex);

            int maxCols = Math.max(headers.size(), 1);
            while (rowIterator.hasNext()) {
                Row row = rowIterator.next();
                int rowNum = row.getRowNum() + 1; // 1-based Excel row number
                List<String> cols = readXlsxRowValues(row, formatter, maxCols);
                boolean allBlank = cols.stream().allMatch(String::isBlank);
                if (allBlank) {
                    continue;
                }
                parseRowValues(rowNum, colIndex, cols, results, errors, seenKeys);
            }
        } catch (IOException ex) {
            throw new BadRequestException("Failed to read statistics XLSX: " + ex.getMessage());
        }

        if (!errors.isEmpty()) {
            throw new ImportValidationException(
                    "Import failed: " + errors.size() + " row validation error(s) found in XLSX",
                    errors
            );
        }
        return results;
    }

    private void ensureUnitColumnPresent(Map<String, Integer> colIndex) {
        if (!colIndex.containsKey("unit_code") && !colIndex.containsKey("unit_id")) {
            throw new BadRequestException("Statistics file header must include 'unit_code' or 'unit_id'");
        }
    }

    private Map<String, Integer> buildColumnIndex(List<String> headers) {
        Map<String, Integer> colIndex = new HashMap<>();
        for (int i = 0; i < headers.size(); i++) {
            String key = headers.get(i).trim().toLowerCase(Locale.ROOT);
            if (!key.isEmpty()) {
                colIndex.put(key, i);
            }
        }
        return colIndex;
    }

    private List<String> readXlsxRowValues(Row row, DataFormatter formatter, int width) {
        int colCount = Math.max(width, row.getLastCellNum());
        List<String> values = new ArrayList<>(Math.max(colCount, 0));
        for (int c = 0; c < colCount; c++) {
            Cell cell = row.getCell(c, Row.MissingCellPolicy.RETURN_BLANK_AS_NULL);
            values.add(cell == null ? "" : formatter.formatCellValue(cell).trim());
        }
        return values;
    }

    private void parseRowValues(
            int rowNum,
            Map<String, Integer> colIndex,
            List<String> cols,
            List<ParsedTabularStat> results,
            List<RowValidationError> errors,
            Set<String> seenKeys
    ) {
        int errorCountBefore = errors.size();

        String unitCode = firstNonBlank(valueAt(cols, colIndex, "unit_code"), valueAt(cols, colIndex, "unit_id"));
        if (unitCode == null) {
            errors.add(new RowValidationError(rowNum, "unit_code", "Missing required unit_code/unit_id"));
        }

        String rawIndex = valueAt(cols, colIndex, "index_name");
        String indexName = rawIndex == null ? "NDVI" : rawIndex.toUpperCase(Locale.ROOT);
        if (indexName.length() > 30) {
            errors.add(new RowValidationError(rowNum, "index_name", "index_name exceeds 30 characters"));
        }

        Double mean = parseDoubleField(rowNum, "mean_value",
                firstNonBlank(valueAt(cols, colIndex, "mean_value"), valueAt(cols, colIndex, "mean_ndvi")),
                errors);
        Double median = parseDoubleField(rowNum, "median_value",
                firstNonBlank(valueAt(cols, colIndex, "median_value"), valueAt(cols, colIndex, "median_ndvi")),
                errors);
        Double std = parseDoubleField(rowNum, "std_value",
                firstNonBlank(valueAt(cols, colIndex, "std_value"), valueAt(cols, colIndex, "std_ndvi")),
                errors);
        Double min = parseDoubleField(rowNum, "min_value",
                firstNonBlank(valueAt(cols, colIndex, "min_value"), valueAt(cols, colIndex, "min_ndvi")),
                errors);
        Double max = parseDoubleField(rowNum, "max_value",
                firstNonBlank(valueAt(cols, colIndex, "max_value"), valueAt(cols, colIndex, "max_ndvi")),
                errors);
        Integer pixelCount = parseIntegerField(rowNum, "pixel_count",
                firstNonBlank(valueAt(cols, colIndex, "pixel_count"), valueAt(cols, colIndex, "vegetation_pixel_count")),
                errors);

        if (BOUNDED_INDICES.contains(indexName)) {
            validateRange(rowNum, "mean_value", mean, -1.0, 1.0, errors);
            validateRange(rowNum, "median_value", median, -1.0, 1.0, errors);
            validateRange(rowNum, "min_value", min, -1.0, 1.0, errors);
            validateRange(rowNum, "max_value", max, -1.0, 1.0, errors);
        }

        if (std != null && std < 0.0) {
            errors.add(new RowValidationError(rowNum, "std_value", "std_value must not be negative"));
        }
        if (min != null && max != null && min > max) {
            errors.add(new RowValidationError(rowNum, "min_value", "min_value cannot exceed max_value"));
        }
        if (pixelCount != null && pixelCount < 0) {
            errors.add(new RowValidationError(rowNum, "pixel_count", "pixel_count must not be negative"));
        }

        if (unitCode != null) {
            String dedupKey = unitCode + "::" + indexName;
            if (!seenKeys.add(dedupKey)) {
                errors.add(new RowValidationError(rowNum, "unit_code",
                        "Duplicate record for unit '" + unitCode + "' and index '" + indexName + "'"));
            }
        }

        if (errors.size() == errorCountBefore) {
            results.add(new ParsedTabularStat(unitCode, indexName, mean, median, std, min, max, pixelCount));
        }
    }

    private void validateRange(
            int rowNum,
            String field,
            Double value,
            double min,
            double max,
            List<RowValidationError> errors
    ) {
        if (value != null && (value < min || value > max)) {
            errors.add(new RowValidationError(rowNum, field,
                    field + " must be within [" + min + ", " + max + "], got: " + value));
        }
    }

    private Double parseDoubleField(int rowNum, String field, String raw, List<RowValidationError> errors) {
        if (raw == null || raw.isBlank()) {
            return null;
        }
        try {
            double val = Double.parseDouble(raw);
            if (!Double.isFinite(val)) {
                errors.add(new RowValidationError(rowNum, field, "Value must be finite: " + raw));
                return null;
            }
            return val;
        } catch (NumberFormatException ex) {
            errors.add(new RowValidationError(rowNum, field, "Invalid number: " + raw));
            return null;
        }
    }

    private Integer parseIntegerField(int rowNum, String field, String raw, List<RowValidationError> errors) {
        if (raw == null || raw.isBlank()) {
            return null;
        }
        try {
            return Integer.parseInt(raw);
        } catch (NumberFormatException ex) {
            errors.add(new RowValidationError(rowNum, field, "Invalid integer: " + raw));
            return null;
        }
    }

    private List<String> splitCsvLine(String line) {
        List<String> values = new ArrayList<>();
        StringBuilder current = new StringBuilder();
        boolean inQuotes = false;
        for (int i = 0; i < line.length(); i++) {
            char ch = line.charAt(i);
            if (ch == '"') {
                if (inQuotes && i + 1 < line.length() && line.charAt(i + 1) == '"') {
                    current.append('"');
                    i++;
                } else {
                    inQuotes = !inQuotes;
                }
            } else if (ch == ',' && !inQuotes) {
                values.add(current.toString().trim());
                current.setLength(0);
            } else {
                current.append(ch);
            }
        }
        values.add(current.toString().trim());
        return values;
    }

    private String valueAt(List<String> cols, Map<String, Integer> colIndex, String name) {
        Integer idx = colIndex.get(name);
        if (idx == null || idx >= cols.size()) {
            return null;
        }
        String val = cols.get(idx);
        return val == null || val.isBlank() ? null : val.trim();
    }

    private String firstNonBlank(String... values) {
        for (String v : values) {
            if (v != null && !v.isBlank()) {
                return v.trim();
            }
        }
        return null;
    }
}
