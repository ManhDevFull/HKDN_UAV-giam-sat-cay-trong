"""Unit tests for reflectance calibration (M2.3), radiometric QA (M2.5), and G1 (<5%) verification."""

from __future__ import annotations

import numpy as np
import pytest

from agriscan.calibration.quality_check import (
    check_band_quality,
    check_radiometric_quality,
    check_target_drift,
)
from agriscan.calibration.reflectance import (
    apply_reflectance_calibration,
    extract_panel_dn,
    fit_empirical_line,
    interpolate_calibration_models,
    verify_calibration_stability,
)


def test_extract_panel_dn_trims_glare_border_and_ignores_saturated():
    band = np.full((100, 100), 1200.0, dtype=np.float32)
    # Contaminate outer border of ROI (10..50, 10..50) with glare
    band[10:15, 10:50] = 4095.0
    band[45:50, 10:50] = 50.0
    stats = extract_panel_dn(band, (10, 10, 40, 40), trim_fraction=0.2)
    assert stats["median_dn"] == pytest.approx(1200.0)
    assert stats["saturated_pixels"] == 0


def test_fit_empirical_line_four_panels_and_apply():
    # True linear relation: R = 0.00025 * DN - 0.01
    dns = [120.0, 880.0, 1800.0, 3440.0]
    refs = [0.02, 0.21, 0.44, 0.85]
    model = fit_empirical_line(dns, refs)
    assert model["method"] == "empirical_line"
    assert model["slope"] == pytest.approx(0.00025, rel=1e-6)
    assert model["intercept"] == pytest.approx(-0.01, abs=1e-6)
    assert model["r_squared"] == pytest.approx(1.0, abs=1e-6)

    bands = {
        "red": np.array([[880.0, np.nan], [5000.0, 0.0]], dtype=np.float32),
    }
    calibrated = apply_reflectance_calibration(bands, {"red": model})
    red = calibrated["red"]
    assert red.dtype == np.float32
    assert red[0, 0] == pytest.approx(0.21, abs=1e-5)
    assert np.isnan(red[0, 1])
    assert red[1, 0] == pytest.approx(1.0)  # clipped to 1.0
    assert red[1, 1] == pytest.approx(0.0)  # clipped to 0.0


def test_fit_one_point_calibration_and_interpolation():
    before = {"red": fit_empirical_line([1000.0], [0.5], dark_level=0.0)}
    after = {"red": fit_empirical_line([2000.0], [0.5], dark_level=0.0)}
    assert before["red"]["method"] == "one_point"
    assert before["red"]["slope"] == pytest.approx(0.0005)
    assert after["red"]["slope"] == pytest.approx(0.00025)

    mid = interpolate_calibration_models(before, after, weight=0.5)
    assert mid["red"]["slope"] == pytest.approx(0.000375)


def test_verify_calibration_stability_g1_pass_and_fail():
    passing = [
        {"label": "morning", "red": 0.120, "nir": 0.480},
        {"label": "noon", "red": 0.123, "nir": 0.490},
        {"label": "afternoon", "red": 0.118, "nir": 0.475},
    ]
    res_pass = verify_calibration_stability(passing, max_deviation_percent=5.0)
    assert res_pass["passed"] is True
    assert res_pass["bands"]["red"]["max_deviation_percent"] < 5.0
    assert res_pass["bands"]["nir"]["max_deviation_percent"] < 5.0

    failing = [
        {"label": "morning", "red": 0.120, "nir": 0.480},
        {"label": "noon", "red": 0.160, "nir": 0.490},
        {"label": "afternoon", "red": 0.118, "nir": 0.475},
    ]
    res_fail = verify_calibration_stability(failing, max_deviation_percent=5.0)
    assert res_fail["passed"] is False
    assert res_fail["bands"]["red"]["passed"] is False
    assert res_fail["bands"]["nir"]["passed"] is True


def test_radiometric_quality_checks_detect_saturation_underexposure_and_drift():
    bands = {
        "red": np.full((10, 10), 4095.0, dtype=np.float32),  # overexposed
        "nir": np.full((10, 10), 50.0, dtype=np.float32),    # underexposed
    }
    band_qa = check_band_quality(bands, white_level=4095.0)
    assert band_qa["passed"] is False
    assert "red:overexposed" in band_qa["flags"]
    assert "nir:underexposed" in band_qa["flags"]

    drift_qa = check_target_drift({"red": 1000.0}, {"red": 1300.0}, max_drift_ratio=0.15)
    assert drift_qa["passed"] is False
    assert "red:illumination_drift" in drift_qa["flags"]

    combined = check_radiometric_quality(
        {"red": np.full((10, 10), 1000.0, dtype=np.float32)},
        before_dns={"red": 1000.0},
        after_dns={"red": 1050.0},
    )
    assert combined["status"] == "passed"
    assert combined["flags"] == []
