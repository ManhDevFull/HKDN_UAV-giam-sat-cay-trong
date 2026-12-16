package com.agriscan.repository;

import com.agriscan.entity.IndexValue;
import org.springframework.data.jpa.repository.EntityGraph;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.UUID;

public interface IndexValueRepository extends JpaRepository<IndexValue, UUID> {

    @EntityGraph(attributePaths = "unit")
    List<IndexValue> findBySurveyId(UUID surveyId);

    long countBySurveyId(UUID surveyId);

    boolean existsBySurveyId(UUID surveyId);

    void deleteBySurveyId(UUID surveyId);
}
