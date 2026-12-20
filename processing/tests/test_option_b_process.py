"""Unit tests cho chuẩn hóa Phương án B trong lệnh process và lọc GPS lỗi trước ODM."""

from __future__ import annotations

from pathlib import Path
import numpy as np
import pytest

from agriscan.calibration.option_b import (
    apply_option_b_normalization,
    inspect_panel_exposure,
    is_valid_gps,
)
from agriscan.mosaicking.odm_runner import _write_positions


def test_is_valid_gps_filters_zero_and_outside_vietnam():
    assert is_valid_gps({"longitude": 108.2131, "latitude": 16.0771, "altitude": 9.2}) == (True, "valid")
    assert is_valid_gps({"longitude": 0.0, "latitude": 16.0771, "altitude": 9.2})[0] is False
    assert is_valid_gps({"longitude": 1912.4333, "latitude": 16.0771, "altitude": 9.2})[0] is False
    assert is_valid_gps({"longitude": 120.5, "latitude": 35.0, "altitude": 10.0})[0] is False
    assert is_valid_gps(None) == (False, "missing_gps")


def test_inspect_panel_exposure_thresholds():
    ok = {"red": np.full((20, 20), 1700.0, dtype=np.float32),
          "green": np.full((20, 20), 1900.0, dtype=np.float32),
          "nir": np.full((20, 20), 950.0, dtype=np.float32)}
    assert inspect_panel_exposure(ok)["qc"] == "PASS"

    warn = dict(ok, green=np.full((20, 20), 3300.0, dtype=np.float32))
    assert inspect_panel_exposure(warn)["qc"] == "WARN_>80%"

    clip = dict(ok, green=np.full((20, 20), 3947.0, dtype=np.float32))
    assert inspect_panel_exposure(clip)["qc"] == "FAIL_CLIPPED"


def test_apply_option_b_normalization_linear_interpolation():
    channels = {
        "R": np.full((4, 4), 510, dtype=np.uint16),
        "G1": np.full((4, 4), 610, dtype=np.uint16),
        "G2": np.full((4, 4), 610, dtype=np.uint16),
        "B": np.full((4, 4), 1010, dtype=np.uint16),
    }
    cal = {
        "dark_means_dn": {"red": 10.0, "green": 10.0, "nir": 10.0},
        "white_before_net_dn": {"red": 2000.0, "green": 2000.0, "nir": 2000.0},
        "white_after_net_dn": {"red": 1000.0, "green": 1000.0, "nir": 1000.0},
    }
    # At weight=0.5, interpolated white = 1500.0 -> R=500/1500=0.3333, G=600/1500=0.4, N=1000/1500=0.6667
    out = apply_option_b_normalization(channels, cal, weight=0.5)
    assert out.shape == (4, 4, 3)
    assert np.allclose(out[:, :, 0], 500.0 / 1500.0, atol=1e-4)
    assert np.allclose(out[:, :, 1], 600.0 / 1500.0, atol=1e-4)
    assert np.allclose(out[:, :, 2], 1000.0 / 1500.0, atol=1e-4)


def test_odm_write_positions_skips_bad_gps_when_enough_valid(tmp_path: Path):
    imgs = [tmp_path / f"frame_{i:05d}.tif" for i in range(1, 5)]
    for p in imgs:
        p.write_bytes(b"")
    supplied = {
        "frame_00001.tif": {"longitude": 108.2131, "latitude": 16.0771, "altitude": 9.0},
        "frame_00002.tif": {"longitude": 108.2132, "latitude": 16.0772, "altitude": 9.1},
        "frame_00003.tif": {"longitude": 108.2133, "latitude": 16.0773, "altitude": 9.2},
        "frame_00004.tif": {"longitude": 0.0, "latitude": 16.0773, "altitude": 9.2},  # Bad GPS
    }
    geo_txt = tmp_path / "geo.txt"
    skipped = _write_positions(imgs, supplied, geo_txt, skip_invalid_gps=True)
    assert len(skipped) == 1
    assert "frame_00004.tif" in skipped[0]
    lines = geo_txt.read_text(encoding="utf-8").strip().splitlines()
    assert lines[0] == "EPSG:4326"
    assert len(lines) == 4  # Header + 3 valid images
