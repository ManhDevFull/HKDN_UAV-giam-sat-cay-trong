package com.agriscan.service;

import com.agriscan.exception.BadRequestException;
import org.springframework.stereotype.Component;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.CodingErrorAction;
import java.nio.charset.StandardCharsets;
import java.util.Locale;
import java.util.Set;
import java.util.zip.ZipEntry;
import java.util.zip.ZipInputStream;

@Component
public class FileMagicValidator {

    private static final int HEADER_BYTES = 8192;
    private static final int MAX_ZIP_ENTRIES_INSPECTED = 200;

    private static final Set<String> TEXT_EXTENSIONS = Set.of(".csv", ".json", ".geojson");

    /**
     * Validates actual file bytes (magic numbers / container structure) against the declared extension,
     * ignoring client-supplied Content-Type headers.
     */
    public void validate(MultipartFile file, String normalizedExtension) {
        if (file == null || file.isEmpty()) {
            throw new BadRequestException("Uploaded file must not be empty");
        }
        String ext = normalizedExtension.toLowerCase(Locale.ROOT);
        byte[] header = readHeaderBytes(file);

        switch (ext) {
            case ".jpg", ".jpeg" -> {
                if (!startsWith(header, 0xFF, 0xD8, 0xFF)) {
                    throw new BadRequestException("File content does not match JPEG signature");
                }
            }
            case ".png" -> {
                if (!startsWith(header, 0x89, 0x50, 0x4E, 0x47, 0x0D, 0x0A, 0x1A, 0x0A)) {
                    throw new BadRequestException("File content does not match PNG signature");
                }
            }
            case ".webp" -> {
                if (header.length < 12
                        || !startsWith(header, 'R', 'I', 'F', 'F')
                        || header[8] != 'W' || header[9] != 'E' || header[10] != 'B' || header[11] != 'P') {
                    throw new BadRequestException("File content does not match WEBP signature");
                }
            }
            case ".pdf" -> {
                if (!startsWith(header, '%', 'P', 'D', 'F', '-')) {
                    throw new BadRequestException("File content does not match PDF signature");
                }
            }
            case ".tif", ".tiff" -> {
                boolean littleEndian = startsWith(header, 0x49, 0x49, 0x2A, 0x00)
                        || startsWith(header, 0x49, 0x49, 0x2B, 0x00);
                boolean bigEndian = startsWith(header, 0x4D, 0x4D, 0x00, 0x2A)
                        || startsWith(header, 0x4D, 0x4D, 0x00, 0x2B);
                if (!littleEndian && !bigEndian) {
                    throw new BadRequestException("File content does not match GeoTIFF/TIFF signature");
                }
            }
            case ".xlsx" -> validateOfficeOpenXml(file, "xl/", ".xlsx");
            case ".docx" -> validateOfficeOpenXml(file, "word/", ".docx");
            case ".csv", ".json", ".geojson" -> validateSafeText(header, ext);
            default -> throw new BadRequestException("Unsupported file extension: " + ext);
        }
    }

    public boolean isTextExtension(String ext) {
        return TEXT_EXTENSIONS.contains(ext.toLowerCase(Locale.ROOT));
    }

    private byte[] readHeaderBytes(MultipartFile file) {
        try (InputStream is = file.getInputStream()) {
            return is.readNBytes(HEADER_BYTES);
        } catch (IOException ex) {
            throw new BadRequestException("Unable to inspect uploaded file bytes");
        }
    }

    private void validateOfficeOpenXml(MultipartFile file, String requiredPrefix, String ext) {
        byte[] header = readHeaderBytes(file);
        if (!startsWith(header, 0x50, 0x4B, 0x03, 0x04)) {
            throw new BadRequestException("File content does not match " + ext + " ZIP container signature");
        }
        boolean hasContentTypes = false;
        boolean hasExpectedPart = false;
        int inspected = 0;

        try (ZipInputStream zis = new ZipInputStream(file.getInputStream())) {
            ZipEntry entry;
            while ((entry = zis.getNextEntry()) != null && inspected < MAX_ZIP_ENTRIES_INSPECTED) {
                inspected++;
                String name = entry.getName();
                if (name.contains("..")) {
                    throw new BadRequestException("Invalid archive entry path in " + ext);
                }
                if ("[Content_Types].xml".equals(name)) {
                    hasContentTypes = true;
                }
                if (name.startsWith(requiredPrefix)) {
                    hasExpectedPart = true;
                }
                if (hasContentTypes && hasExpectedPart) {
                    return;
                }
            }
        } catch (IOException ex) {
            throw new BadRequestException("Corrupted or invalid " + ext + " archive: " + ex.getMessage());
        }

        if (!hasContentTypes || !hasExpectedPart) {
            throw new BadRequestException("File is not a valid " + ext + " document");
        }
    }

    private void validateSafeText(byte[] header, String ext) {
        for (byte b : header) {
            if (b == 0) {
                throw new BadRequestException("Binary NUL bytes are not allowed in " + ext + " file");
            }
        }
        if (startsWith(header, 'M', 'Z') || startsWith(header, 0x7F, 'E', 'L', 'F') || startsWith(header, '#', '!')) {
            throw new BadRequestException("Executable signature is not allowed in " + ext + " file");
        }

        String decoded;
        try {
            decoded = StandardCharsets.UTF_8.newDecoder()
                    .onMalformedInput(CodingErrorAction.REPORT)
                    .onUnmappableCharacter(CodingErrorAction.REPORT)
                    .decode(ByteBuffer.wrap(header))
                    .toString();
        } catch (CharacterCodingException ex) {
            throw new BadRequestException("File " + ext + " must be valid UTF-8 text");
        }

        String trimmed = stripUtf8Bom(decoded).trim();
        String lower = trimmed.toLowerCase(Locale.ROOT);
        if (lower.startsWith("<?php") || lower.startsWith("<script")) {
            throw new BadRequestException("Script content is not allowed in " + ext + " file");
        }

        if (".json".equals(ext) || ".geojson".equals(ext)) {
            if (!trimmed.startsWith("{") && !trimmed.startsWith("[")) {
                throw new BadRequestException("File " + ext + " must contain a JSON object or array");
            }
        }
    }

    private String stripUtf8Bom(String s) {
        return !s.isEmpty() && s.charAt(0) == '\uFEFF' ? s.substring(1) : s;
    }

    private boolean startsWith(byte[] data, int... magic) {
        if (data.length < magic.length) {
            return false;
        }
        for (int i = 0; i < magic.length; i++) {
            if ((data[i] & 0xFF) != (magic[i] & 0xFF)) {
                return false;
            }
        }
        return true;
    }
}
