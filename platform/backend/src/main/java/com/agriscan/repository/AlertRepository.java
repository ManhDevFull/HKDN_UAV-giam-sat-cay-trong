package com.agriscan.repository;

import com.agriscan.entity.Alert;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.EntityGraph;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

public interface AlertRepository extends JpaRepository<Alert, UUID> {

    List<Alert> findBySurveyId(UUID surveyId);

    List<Alert> findByStatus(String status);

    long countBySurveyId(UUID surveyId);

    boolean existsBySurveyId(UUID surveyId);

    boolean existsByAlertCode(String alertCode);

    void deleteBySurveyId(UUID surveyId);

    @EntityGraph(attributePaths = {"survey", "survey.plot", "unit"})
    Optional<Alert> findWithDetailsById(UUID id);

    @Query(
            value = """
                    SELECT a FROM Alert a
                    JOIN FETCH a.survey s
                    JOIN FETCH s.plot p
                    JOIN FETCH a.unit u
                    WHERE (:surveyId IS NULL OR s.id = :surveyId)
                      AND (:plotId IS NULL OR p.id = :plotId)
                      AND (:status IS NULL OR a.status = :status)
                      AND (:severity IS NULL OR a.severity = :severity)
                    """,
            countQuery = """
                    SELECT COUNT(a) FROM Alert a
                    JOIN a.survey s
                    JOIN s.plot p
                    WHERE (:surveyId IS NULL OR s.id = :surveyId)
                      AND (:plotId IS NULL OR p.id = :plotId)
                      AND (:status IS NULL OR a.status = :status)
                      AND (:severity IS NULL OR a.severity = :severity)
                    """
    )
    Page<Alert> findFiltered(
            @Param("surveyId") UUID surveyId,
            @Param("plotId") UUID plotId,
            @Param("status") String status,
            @Param("severity") String severity,
            Pageable pageable
    );
}
