"""Radiometric quality checks for RAW bands and calibration targets (M2.5)."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

import numpy as np


def check_band_quality(
    bands: Mapping[str, np.ndarray],
    *,
    white_level: float = 4095.0,
    max_saturation_ratio: float = 0.01,
    min_mean_ratio: float = 0.05,
) -> dict[str, Any]:
    """Inspect extracted spectral bands for overexposure (saturation) or underexposure."""
    if white_level <= 0:
        raise ValueError("white_level must be positive")
    if not 0.0 <= max_saturation_ratio <= 1.0:
        raise ValueError("max_saturation_ratio must lie in [0, 1]")
    if not 0.0 <= min_mean_ratio <= 1.0:
        raise ValueError("min_mean_ratio must lie in [0, 1]")

    per_band: dict[str, dict[str, Any]] = {}
    warnings: list[str] = []
    flags: list[str] = []

    saturation_threshold = white_level * 0.9985  # e.g. >= 4089 for 12-bit 4095
    low_mean_threshold = white_level * min_mean_ratio

    for name, array in bands.items():
        data = np.asarray(array, dtype=np.float32)
        finite = np.isfinite(data)
        valid = data[finite]
        total = int(data.size)
        valid_count = int(valid.size)

        if valid_count == 0:
            per_band[name] = {
                "valid_pixels": 0,
                "total_pixels": total,
                "mean_dn": None,
                "saturated_ratio": 0.0,
                "flags": ["no_valid_pixels"],
            }
            flags.append(f"{name}:no_valid_pixels")
            warnings.append(f"Band '{name}' has no finite pixels.")
            continue

        mean_dn = float(np.mean(valid))
        sat_count = int(np.count_nonzero(valid >= saturation_threshold))
        sat_ratio = sat_count / valid_count
        band_flags: list[str] = []

        if sat_ratio > max_saturation_ratio:
            band_flags.append("overexposed")
            flags.append(f"{name}:overexposed")
            warnings.append(
                f"Band '{name}' is overexposed: {sat_ratio:.2%} pixels saturated "
                f"(limit {max_saturation_ratio:.2%})."
            )
        if mean_dn < low_mean_threshold:
            band_flags.append("underexposed")
            flags.append(f"{name}:underexposed")
            warnings.append(
                f"Band '{name}' is underexposed: mean DN {mean_dn:.1f} < {low_mean_threshold:.1f}."
            )

        per_band[name] = {
            "valid_pixels": valid_count,
            "total_pixels": total,
            "mean_dn": round(mean_dn, 2),
            "min_dn": round(float(np.min(valid)), 2),
            "max_dn": round(float(np.max(valid)), 2),
            "saturated_ratio": round(sat_ratio, 6),
            "flags": band_flags,
        }

    return {
        "passed": len(flags) == 0,
        "flags": flags,
        "warnings": warnings,
        "bands": per_band,
    }


def check_target_drift(
    before_dns: Mapping[str, float] | None,
    after_dns: Mapping[str, float] | None,
    *,
    max_drift_ratio: float = 0.15,
) -> dict[str, Any]:
    """Compare calibration target DN measured before and after a survey to detect sunlight drift."""
    if not 0.0 <= max_drift_ratio <= 1.0:
        raise ValueError("max_drift_ratio must lie in [0, 1]")

    warnings: list[str] = []
    flags: list[str] = []
    drift_per_band: dict[str, float | None] = {}

    if before_dns is None and after_dns is None:
        flags.append("missing_calibration_targets")
        warnings.append("Both target_before and target_after measurements are missing.")
        return {"passed": False, "flags": flags, "warnings": warnings, "drift_ratio": drift_per_band}

    if before_dns is None or after_dns is None:
        missing = "target_before" if before_dns is None else "target_after"
        flags.append(f"missing_{missing}")
        warnings.append(f"Missing {missing}; cannot verify illumination stability across survey.")
        return {"passed": False, "flags": flags, "warnings": warnings, "drift_ratio": drift_per_band}

    common_bands = sorted(set(before_dns).intersection(after_dns))
    for band in common_bands:
        b_val = float(before_dns[band])
        a_val = float(after_dns[band])
        denom = max((abs(b_val) + abs(a_val)) / 2.0, 1e-6)
        drift = abs(a_val - b_val) / denom
        drift_per_band[band] = round(drift, 6)
        if drift > max_drift_ratio:
            flags.append(f"{band}:illumination_drift")
            warnings.append(
                f"Illumination drift on band '{band}' is {drift:.1%} between before ({b_val:.1f}) "
                f"and after ({a_val:.1f}), exceeding {max_drift_ratio:.1%}."
            )

    return {
        "passed": len(flags) == 0,
        "flags": flags,
        "warnings": warnings,
        "drift_ratio": drift_per_band,
    }


def check_radiometric_quality(
    bands: Mapping[str, np.ndarray],
    *,
    before_dns: Mapping[str, float] | None = None,
    after_dns: Mapping[str, float] | None = None,
    white_level: float = 4095.0,
    max_saturation_ratio: float = 0.01,
    min_mean_ratio: float = 0.05,
    max_drift_ratio: float = 0.15,
) -> dict[str, Any]:
    """Combined radiometric QA report for M2.5."""
    band_qa = check_band_quality(
        bands,
        white_level=white_level,
        max_saturation_ratio=max_saturation_ratio,
        min_mean_ratio=min_mean_ratio,
    )
    drift_qa = check_target_drift(before_dns, after_dns, max_drift_ratio=max_drift_ratio)
    all_flags = band_qa["flags"] + drift_qa["flags"]
    all_warnings = band_qa["warnings"] + drift_qa["warnings"]
    return {
        "status": "passed" if not all_flags else "warning",
        "flags": all_flags,
        "warnings": all_warnings,
        "band_quality": band_qa,
        "illumination_drift": drift_qa,
    }
