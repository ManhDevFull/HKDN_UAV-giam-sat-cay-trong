package com.agriscan.repository;

import com.agriscan.entity.FieldCheck;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.EntityGraph;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

public interface FieldCheckRepository extends JpaRepository<FieldCheck, UUID> {

    List<FieldCheck> findByAlertIdOrderByCheckedAtDesc(UUID alertId);

    @EntityGraph(attributePaths = {"alert", "alert.survey", "alert.survey.plot", "alert.unit"})
    Optional<FieldCheck> findWithDetailsById(UUID id);

    @Query(
            value = """
                    SELECT fc FROM FieldCheck fc
                    JOIN FETCH fc.alert a
                    JOIN FETCH a.survey s
                    JOIN FETCH s.plot p
                    JOIN FETCH a.unit u
                    WHERE (:alertId IS NULL OR a.id = :alertId)
                      AND (:surveyId IS NULL OR s.id = :surveyId)
                      AND (:plotId IS NULL OR p.id = :plotId)
                      AND (:conclusion IS NULL OR fc.conclusion = :conclusion)
                    """,
            countQuery = """
                    SELECT COUNT(fc) FROM FieldCheck fc
                    JOIN fc.alert a
                    JOIN a.survey s
                    JOIN s.plot p
                    WHERE (:alertId IS NULL OR a.id = :alertId)
                      AND (:surveyId IS NULL OR s.id = :surveyId)
                      AND (:plotId IS NULL OR p.id = :plotId)
                      AND (:conclusion IS NULL OR fc.conclusion = :conclusion)
                    """
    )
    Page<FieldCheck> findFiltered(
            @Param("alertId") UUID alertId,
            @Param("surveyId") UUID surveyId,
            @Param("plotId") UUID plotId,
            @Param("conclusion") String conclusion,
            Pageable pageable
    );
}
