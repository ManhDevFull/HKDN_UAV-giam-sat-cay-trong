package com.agriscan.service;

import com.agriscan.exception.BadRequestException;
import com.agriscan.exception.ResourceNotFoundException;
import org.springframework.beans.factory.annotation.Value;
import org.springframework.core.io.Resource;
import org.springframework.core.io.UrlResource;
import org.springframework.stereotype.Service;
import org.springframework.web.multipart.MultipartFile;

import java.io.IOException;
import java.io.InputStream;
import java.net.MalformedURLException;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.stream.Stream;

@Service
public class StorageService {

    public static final long MAX_STANDARD_FILE_SIZE_BYTES = 10L * 1024 * 1024;
    private static final Set<String> RASTER_EXTENSIONS = Set.of(".tif", ".tiff");

    private final Path rootLocation;
    private final FileMagicValidator fileMagicValidator;

    public StorageService(
            @Value("${agriscan.storage.root:./storage}") String storageRoot,
            FileMagicValidator fileMagicValidator
    ) {
        this.rootLocation = Paths.get(storageRoot).toAbsolutePath().normalize();
        this.fileMagicValidator = fileMagicValidator;
    }

    /**
     * Saves an uploaded survey result file under a server-generated path inside
     * plots/{plotId}/surveys/{surveyId}/, ignoring client directory paths.
     */
    public String storeSurveyFile(UUID plotId, UUID surveyId, SurveyResultFileType fileType, MultipartFile file) {
        if (file == null || file.isEmpty()) {
            throw new BadRequestException("Uploaded file for '" + fileType.getKey() + "' must not be empty");
        }

        String extension = validateAndResolveExtension(file.getOriginalFilename(), fileType.getAllowedExtensions(), fileType.getKey());
        validateFileSizeAndMagic(file, extension, fileType.getKey());

        String serverFileName = fileType.getBaseName() + extension;
        Path surveyDir = resolveSurveyDirectory(plotId, surveyId);
        Path targetFile = surveyDir.resolve(serverFileName).normalize();

        if (!targetFile.startsWith(surveyDir)) {
            throw new BadRequestException("Invalid target storage path");
        }

        try {
            Files.createDirectories(surveyDir);
            deleteSiblingExtensions(surveyDir, fileType, serverFileName);
            try (InputStream inputStream = file.getInputStream()) {
                Files.copy(inputStream, targetFile, StandardCopyOption.REPLACE_EXISTING);
            }
            return "plots/" + plotId + "/surveys/" + surveyId + "/" + serverFileName;
        } catch (IOException ex) {
            throw new IllegalStateException("Failed to store file '" + fileType.getKey() + "'", ex);
        }
    }

    public Optional<Path> findSurveyFilePath(UUID plotId, UUID surveyId, SurveyResultFileType fileType) {
        Path surveyDir = resolveSurveyDirectory(plotId, surveyId);
        if (!Files.isDirectory(surveyDir)) {
            return Optional.empty();
        }
        for (String ext : fileType.getAllowedExtensions()) {
            Path candidate = surveyDir.resolve(fileType.getBaseName() + ext).normalize();
            if (candidate.startsWith(surveyDir) && Files.isRegularFile(candidate) && Files.isReadable(candidate)) {
                return Optional.of(candidate);
            }
        }
        return Optional.empty();
    }

    public Resource loadSurveyFileAsResource(UUID plotId, UUID surveyId, SurveyResultFileType fileType) {
        Path filePath = findSurveyFilePath(plotId, surveyId, fileType)
                .orElseThrow(() -> new ResourceNotFoundException(
                        "File '" + fileType.getKey() + "' not found for survey: " + surveyId));
        try {
            Resource resource = new UrlResource(filePath.toUri());
            if (!resource.exists() || !resource.isReadable()) {
                throw new ResourceNotFoundException("File '" + fileType.getKey() + "' is not readable");
            }
            return resource;
        } catch (MalformedURLException ex) {
            throw new IllegalStateException("Could not load file resource", ex);
        }
    }

    public Optional<String> readSurveyFileAsString(UUID plotId, UUID surveyId, SurveyResultFileType fileType) {
        return findSurveyFilePath(plotId, surveyId, fileType).map(path -> {
            try {
                return Files.readString(path, StandardCharsets.UTF_8);
            } catch (IOException ex) {
                throw new IllegalStateException("Failed to read stored file '" + fileType.getKey() + "'", ex);
            }
        });
    }

    public void deleteSurveyDirectory(UUID plotId, UUID surveyId) {
        Path surveyDir = resolveSurveyDirectory(plotId, surveyId);
        if (!Files.exists(surveyDir)) {
            return;
        }
        try (Stream<Path> walk = Files.walk(surveyDir)) {
            walk.sorted(Comparator.reverseOrder()).forEach(path -> {
                try {
                    Files.deleteIfExists(path);
                } catch (IOException ex) {
                    throw new IllegalStateException("Failed to clean up survey storage path", ex);
                }
            });
        } catch (IOException ex) {
            throw new IllegalStateException("Failed to walk survey storage directory", ex);
        }
    }

    public String detectMediaType(Path path, SurveyResultFileType fileType) {
        String name = path.getFileName().toString().toLowerCase(Locale.ROOT);
        if (name.endsWith(".png")) return "image/png";
        if (name.endsWith(".jpg") || name.endsWith(".jpeg")) return "image/jpeg";
        if (name.endsWith(".webp")) return "image/webp";
        if (name.endsWith(".pdf")) return "application/pdf";
        if (name.endsWith(".docx")) return "application/vnd.openxmlformats-officedocument.wordprocessingml.document";
        if (name.endsWith(".xlsx")) return "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet";
        if (name.endsWith(".geojson")) return "application/geo+json";
        if (name.endsWith(".json")) return "application/json";
        if (name.endsWith(".csv")) return "text/csv";
        if (name.endsWith(".tif") || name.endsWith(".tiff")) return "image/tiff";
        return fileType == SurveyResultFileType.PROCESSING_REPORT ? "application/json" : "application/octet-stream";
    }

    public void validateFileSizeAndMagic(MultipartFile file, String extension, String label) {
        if (!RASTER_EXTENSIONS.contains(extension.toLowerCase(Locale.ROOT))
                && file.getSize() > MAX_STANDARD_FILE_SIZE_BYTES) {
            throw new BadRequestException("File '" + label + "' exceeds maximum allowed size of 10MB");
        }
        fileMagicValidator.validate(file, extension);
    }

    private Path resolveSurveyDirectory(UUID plotId, UUID surveyId) {
        if (plotId == null || surveyId == null) {
            throw new BadRequestException("plotId and surveyId are required for storage resolution");
        }
        Path dir = rootLocation
                .resolve("plots")
                .resolve(plotId.toString())
                .resolve("surveys")
                .resolve(surveyId.toString())
                .normalize();
        if (!dir.startsWith(rootLocation)) {
            throw new BadRequestException("Invalid storage directory");
        }
        return dir;
    }

    private String validateAndResolveExtension(String originalFilename, List<String> allowedExtensions, String label) {
        if (originalFilename == null || originalFilename.isBlank()) {
            return allowedExtensions.get(0);
        }
        String sanitized = Paths.get(originalFilename).getFileName().toString().trim();
        int dotIndex = sanitized.lastIndexOf('.');
        if (dotIndex < 0) {
            throw new BadRequestException("File '" + label + "' must have a valid extension: " + allowedExtensions);
        }
        String ext = sanitized.substring(dotIndex).toLowerCase(Locale.ROOT);
        if (!allowedExtensions.contains(ext)) {
            throw new BadRequestException("Unsupported file extension '" + ext + "' for '" + label
                    + "'. Allowed: " + allowedExtensions);
        }
        return ext;
    }

    private void deleteSiblingExtensions(Path surveyDir, SurveyResultFileType fileType, String keepFileName) throws IOException {
        for (String ext : fileType.getAllowedExtensions()) {
            String candidateName = fileType.getBaseName() + ext;
            if (!candidateName.equals(keepFileName)) {
                Files.deleteIfExists(surveyDir.resolve(candidateName).normalize());
            }
        }
    }
}
