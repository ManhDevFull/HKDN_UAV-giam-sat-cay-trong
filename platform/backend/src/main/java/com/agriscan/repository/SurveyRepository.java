package com.agriscan.repository;

import com.agriscan.entity.Survey;
import org.springframework.data.domain.Page;
import org.springframework.data.domain.Pageable;
import org.springframework.data.jpa.repository.EntityGraph;
import org.springframework.data.jpa.repository.JpaRepository;
import org.springframework.data.jpa.repository.Query;
import org.springframework.data.repository.query.Param;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

public interface SurveyRepository extends JpaRepository<Survey, UUID> {

    @EntityGraph(attributePaths = "plot")
    List<Survey> findByPlotIdOrderByStartedAtDesc(UUID plotId);

    @EntityGraph(attributePaths = "plot")
    @Query("""
            SELECT s FROM Survey s
            WHERE (:plotId IS NULL OR s.plot.id = :plotId)
              AND (:status IS NULL OR :status = '' OR UPPER(s.processingStatus) = UPPER(:status))
            """)
    Page<Survey> searchSurveys(@Param("plotId") UUID plotId, @Param("status") String status, Pageable pageable);

    @EntityGraph(attributePaths = "plot")
    Optional<Survey> findWithPlotById(UUID id);

    @EntityGraph(attributePaths = "plot")
    Optional<Survey> findWithPlotBySurveyCode(String surveyCode);

    boolean existsByPlotId(UUID plotId);

    boolean existsBySurveyCode(String surveyCode);

    boolean existsBySurveyCodeAndIdNot(String surveyCode, UUID id);
}
