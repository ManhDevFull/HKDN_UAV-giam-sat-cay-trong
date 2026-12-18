"""Unit tests for Method C temporal anomaly detection (M5.3)."""

from __future__ import annotations

import json

import pytest

from agriscan.anomalies.temporal import (
    compare_survey_outputs,
    detect_temporal,
    temporal_analysis,
)


def _unit(unit_id: str, ndvi: float, *, plot_id: str = "plot-A", row: int = 0, col: int = 0) -> dict:
    lon0 = 108.0 + col * 0.001
    lat0 = 13.7 + row * 0.001
    poly = {
        "type": "Polygon",
        "coordinates": [
            [
                [lon0, lat0],
                [lon0 + 0.001, lat0],
                [lon0 + 0.001, lat0 + 0.001],
                [lon0, lat0 + 0.001],
                [lon0, lat0],
            ]
        ],
    }
    return {
        "unit_id": unit_id,
        "unit_code": unit_id,
        "plot_id": plot_id,
        "row": row,
        "col": col,
        "mean_ndvi": ndvi,
        "valid_pixel_count": 100,
        "vegetation_pixel_count": 80,
        "vegetation_fraction": 0.8,
        "coverage_fraction": 1.0,
        "area_m2": 1.0,
        "geometry": poly,
        "geometry_wgs84": poly,
    }


def test_detect_temporal_flags_significant_ndvi_drop_only():
    ref = [
        _unit("plot-A:0:0", 0.72, row=0, col=0),
        _unit("plot-A:1:0", 0.70, row=0, col=1),
        _unit("plot-A:2:0", 0.65, row=0, col=2),
    ]
    cur = [
        _unit("plot-A:0:0", 0.70, row=0, col=0),  # tiny drop -0.02 -> ok
        _unit("plot-A:1:0", 0.50, row=0, col=1),  # sharp drop -0.20 (-28.6%) -> alert
        _unit("plot-A:2:0", 0.68, row=0, col=2),  # improved +0.03 -> ok
    ]
    candidates = detect_temporal(
        cur,
        ref,
        current_survey_id="survey-002",
        reference_survey_id="survey-001",
        plot_id="plot-A",
    )
    assert len(candidates) == 1
    alert = candidates[0]
    assert alert["unit_id"] == "plot-A:1:0"
    assert alert["anomaly_type"] == "temporal"
    assert alert["method"] == "C"
    assert alert["observed_value"] == pytest.approx(0.50)
    assert alert["reference_value"] == pytest.approx(0.70)
    assert alert["delta_ndvi"] == pytest.approx(-0.20)


def test_temporal_analysis_rejects_different_plots():
    ref = [_unit("plot-A:0:0", 0.70, plot_id="plot-A")]
    cur = [_unit("plot-B:0:0", 0.40, plot_id="plot-B")]
    with pytest.raises(ValueError, match="same plot_id"):
        temporal_analysis(cur, ref)


def test_temporal_analysis_handles_no_matched_units():
    ref = [_unit("plot-A:0:0", 0.70)]
    cur = [_unit("plot-A:9:9", 0.40)]
    report = temporal_analysis(cur, ref, plot_id="plot-A")
    assert report["status"] == "no_matched_units"
    assert report["candidates"] == []


def test_compare_survey_outputs_exports_group_c_geojson_and_csv(tmp_path):
    ref_dir = tmp_path / "survey_001"
    cur_dir = tmp_path / "survey_002"
    out_dir = tmp_path / "temporal_out"
    (ref_dir / "maps").mkdir(parents=True)
    (cur_dir / "maps").mkdir(parents=True)

    ref_records = [
        _unit("plot-A:0:0", 0.75, row=0, col=0),
        _unit("plot-A:1:0", 0.74, row=0, col=1),
        _unit("plot-A:2:0", 0.72, row=0, col=2),
    ]
    cur_records = [
        _unit("plot-A:0:0", 0.52, row=0, col=0),  # dropped
        _unit("plot-A:1:0", 0.55, row=0, col=1),  # dropped (adjacent to 0:0 -> merged!)
        _unit("plot-A:2:0", 0.71, row=0, col=2),  # healthy
    ]

    (ref_dir / "maps" / "statistics.json").write_text(
        json.dumps({"survey_id": "s-001", "plot_id": "plot-A", "crs_metadata": {"crs": "EPSG:32648"}, "records": ref_records}),
        encoding="utf-8",
    )
    (cur_dir / "maps" / "statistics.json").write_text(
        json.dumps({"survey_id": "s-002", "plot_id": "plot-A", "crs_metadata": {"crs": "EPSG:32648"}, "records": cur_records}),
        encoding="utf-8",
    )

    report = compare_survey_outputs(cur_dir, ref_dir, out_dir)
    assert report["matched_unit_count"] == 3
    assert report["candidate_count"] == 2
    assert report["alert_count"] == 1  # two edge-adjacent cells merged into 1 cluster alert

    geojson = json.loads((out_dir / "alerts.geojson").read_text(encoding="utf-8"))
    assert geojson["type"] == "FeatureCollection"
    assert len(geojson["features"]) == 1
    props = geojson["features"][0]["properties"]
    assert props["anomaly_type"] == "temporal"
    assert props["survey_id"] == "s-002"
    assert props["reference_survey_id"] == "s-001"
    assert props["status"] == "PENDING"
    assert (out_dir / "alerts.csv").is_file()
    assert (out_dir / "temporal_report.json").is_file()


def test_relative_signal_cannot_be_compared_across_surveys(tmp_path):
    (tmp_path / "maps").mkdir()
    (tmp_path / "maps/statistics.json").write_text(json.dumps({"survey_id":"x", "plot_id":"p"}))
    (tmp_path / "summary.json").write_text(json.dumps({
        "analysis_eligibility": {"cross_survey_comparison": False}}))
    with pytest.raises(ValueError, match="not eligible"):
        compare_survey_outputs(tmp_path, tmp_path, tmp_path / "output")
