package com.agriscan.repository;

import com.agriscan.entity.AnalysisUnit;
import org.springframework.data.jpa.repository.JpaRepository;

import java.util.List;
import java.util.Optional;
import java.util.UUID;

public interface AnalysisUnitRepository extends JpaRepository<AnalysisUnit, UUID> {

    List<AnalysisUnit> findByPlotId(UUID plotId);

    Optional<AnalysisUnit> findByPlotIdAndUnitCode(UUID plotId, String unitCode);

    boolean existsByPlotId(UUID plotId);
}
