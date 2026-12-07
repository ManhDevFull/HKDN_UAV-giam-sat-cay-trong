"""Reflectance calibration using reference target panels (M2.3) and G1 (<5%) stability verification."""

from __future__ import annotations

import json
import math
import warnings
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

import numpy as np
import rasterio
from rasterio.errors import NotGeoreferencedWarning
from rasterio.transform import Affine

from agriscan.calibration.band_extractor import extract_rgn_bands
from agriscan.calibration.quality_check import check_radiometric_quality
from agriscan.io.raw_reader import read_raw


def extract_panel_dn(
    band: np.ndarray,
    roi: tuple[int, int, int, int],
    *,
    trim_fraction: float = 0.2,
    white_level: float = 4095.0,
) -> dict[str, Any]:
    """Extract robust median DN from a rectangular ROI (x, y, width, height) on a target panel.

    Trims ``trim_fraction`` from each border of the ROI to avoid panel-edge glare/mixing.
    """
    if band.ndim != 2:
        raise ValueError(f"Expected 2D band array, got shape {band.shape}")
    if not 0.0 <= trim_fraction < 0.45:
        raise ValueError("trim_fraction must lie in [0.0, 0.45)")

    x, y, w, h = (int(v) for v in roi)
    if w <= 0 or h <= 0:
        raise ValueError(f"ROI width and height must be positive, got {roi}")

    height, width = band.shape
    if x < 0 or y < 0 or x + w > width or y + h > height:
        raise ValueError(f"ROI {roi} is outside band dimensions ({width}x{height})")

    dx = round(w * trim_fraction)
    dy = round(h * trim_fraction)
    x0, x1 = x + dx, max(x + dx + 1, x + w - dx)
    y0, y1 = y + dy, max(y + dy + 1, y + h - dy)

    patch = np.asarray(band[y0:y1, x0:x1], dtype=np.float64)
    finite = np.isfinite(patch)
    unsaturated = finite & (patch < white_level * 0.9985)
    valid = patch[unsaturated]
    if valid.size == 0:
        raise ValueError("Panel ROI contains no valid unsaturated pixels")

    return {
        "median_dn": float(np.median(valid)),
        "mean_dn": float(np.mean(valid)),
        "std_dn": float(np.std(valid)),
        "pixel_count": int(valid.size),
        "saturated_pixels": int(np.count_nonzero(finite & ~unsaturated)),
        "trimmed_roi": [x0, y0, x1 - x0, y1 - y0],
    }


def fit_empirical_line(
    measured_dns: Sequence[float],
    reference_reflectances: Sequence[float],
    *,
    dark_level: float = 0.0,
) -> dict[str, Any]:
    """Fit a linear DN -> Reflectance model: R = slope * DN + intercept.

    Supports:
        - Empirical Line Method (2+ target panels via ordinary least squares).
        - One-point calibration (1 panel + dark_level anchored at reflectance 0.0).
    """
    if len(measured_dns) != len(reference_reflectances) or len(measured_dns) == 0:
        raise ValueError("measured_dns and reference_reflectances must be nonempty and equal length")

    x = np.asarray(measured_dns, dtype=np.float64)
    y = np.asarray(reference_reflectances, dtype=np.float64)
    if not np.all(np.isfinite(x)) or not np.all(np.isfinite(y)):
        raise ValueError("DN and reflectance values must be finite numbers")
    if np.any(y < 0.0) or np.any(y > 1.0):
        raise ValueError("Reference reflectance values must lie in [0.0, 1.0]")

    if x.size == 1:
        denom = float(x[0] - dark_level)
        if denom <= 0:
            raise ValueError("Measured panel DN must exceed dark_level for one-point calibration")
        slope = float(y[0]) / denom
        intercept = -slope * float(dark_level)
        return {
            "method": "one_point",
            "slope": slope,
            "intercept": intercept,
            "dark_level": float(dark_level),
            "panel_count": 1,
            "r_squared": None,
        }

    if np.ptp(x) <= 1e-12:
        raise ValueError("Measured panel DNs must vary across panels to fit empirical line")

    slope, intercept = np.polyfit(x, y, 1)
    if slope <= 0:
        raise ValueError(f"Invalid non-positive calibration slope ({slope:.6g}); check panel order")

    predicted = slope * x + intercept
    ss_res = float(np.sum((y - predicted) ** 2))
    ss_tot = float(np.sum((y - np.mean(y)) ** 2))
    r_squared = 1.0 - (ss_res / ss_tot) if ss_tot > 0 else 1.0

    return {
        "method": "empirical_line",
        "slope": float(slope),
        "intercept": float(intercept),
        "dark_level": float(dark_level),
        "panel_count": int(x.size),
        "r_squared": round(r_squared, 6),
    }


def interpolate_calibration_models(
    before_models: Mapping[str, Mapping[str, Any]],
    after_models: Mapping[str, Mapping[str, Any]],
    *,
    weight: float = 0.5,
) -> dict[str, dict[str, Any]]:
    """Linearly interpolate per-band calibration models between before (0.0) and after (1.0)."""
    if not 0.0 <= weight <= 1.0:
        raise ValueError("weight must lie in [0.0, 1.0]")

    common = sorted(set(before_models).intersection(after_models))
    if not common:
        raise ValueError("before_models and after_models share no common bands")

    interpolated: dict[str, dict[str, Any]] = {}
    for band in common:
        b = before_models[band]
        a = after_models[band]
        slope = (1.0 - weight) * float(b["slope"]) + weight * float(a["slope"])
        intercept = (1.0 - weight) * float(b["intercept"]) + weight * float(a["intercept"])
        interpolated[band] = {
            "method": f"interpolated_{b.get('method', 'linear')}",
            "slope": slope,
            "intercept": intercept,
            "weight_after": float(weight),
            "before_slope": float(b["slope"]),
            "after_slope": float(a["slope"]),
        }
    return interpolated


def apply_reflectance_calibration(
    bands: Mapping[str, np.ndarray],
    models: Mapping[str, Mapping[str, Any]],
    *,
    clip_min: float = 0.0,
    clip_max: float = 1.0,
    nodata: float = np.nan,
) -> dict[str, np.ndarray]:
    """Convert raw DN band arrays to calibrated float32 surface reflectance in [0, 1]."""
    calibrated: dict[str, np.ndarray] = {}
    for band_name, array in bands.items():
        if band_name not in models:
            raise ValueError(f"Missing reflectance calibration model for band '{band_name}'")
        model = models[band_name]
        slope = float(model["slope"])
        intercept = float(model["intercept"])

        dn = np.asarray(array, dtype=np.float32)
        valid = np.isfinite(dn)
        refl = np.full(dn.shape, nodata, dtype=np.float32)
        refl[valid] = np.clip(dn[valid] * slope + intercept, clip_min, clip_max).astype(np.float32)
        calibrated[band_name] = refl
    return calibrated


def verify_calibration_stability(
    measurements: Sequence[Mapping[str, Any]],
    *,
    max_deviation_percent: float = 5.0,
    reference_mode: str = "mean",
) -> dict[str, Any]:
    """Verify Milestone G1 criterion: reflectance deviation across 3 timepoints < 5%.

    Formula:
        D(%) = |R_i - R_ref| / R_ref * 100

    Args:
        measurements: Sequence of dicts, e.g.
            [
                {"label": "morning", "red": 0.121, "nir": 0.482},
                {"label": "noon",    "red": 0.124, "nir": 0.490},
                {"label": "afternoon", "red": 0.119, "nir": 0.478},
            ]
        max_deviation_percent: Acceptance threshold in percent (default 5.0%).
        reference_mode: 'mean' (compare each timepoint to mean across timepoints) or 'first'.
    """
    if len(measurements) < 2:
        raise ValueError("At least 2 timepoint measurements are required (3 recommended for G1)")
    if max_deviation_percent <= 0 or not math.isfinite(max_deviation_percent):
        raise ValueError("max_deviation_percent must be positive and finite")
    if reference_mode not in ("mean", "first"):
        raise ValueError("reference_mode must be 'mean' or 'first'")

    band_keys = sorted(
        {k for item in measurements for k in item if k not in ("label", "time", "timestamp", "notes")}
    )
    if not band_keys:
        raise ValueError("Measurements must include at least one numeric band key (e.g. red, nir)")

    band_reports: dict[str, dict[str, Any]] = {}
    all_passed = True

    for band in band_keys:
        values = [float(item[band]) for item in measurements if band in item and item[band] is not None]
        if len(values) < 2:
            raise ValueError(f"Band '{band}' needs at least 2 measurements")
        r_ref = float(np.mean(values)) if reference_mode == "mean" else values[0]
        if r_ref <= 0:
            raise ValueError(f"Reference reflectance for band '{band}' must be positive, got {r_ref}")

        deviations = [abs(v - r_ref) / r_ref * 100.0 for v in values]
        max_dev = max(deviations)
        passed = max_dev < max_deviation_percent
        all_passed = all_passed and passed

        band_reports[band] = {
            "reference_reflectance": round(r_ref, 6),
            "values": [round(v, 6) for v in values],
            "deviations_percent": [round(d, 3) for d in deviations],
            "max_deviation_percent": round(max_dev, 3),
            "passed": passed,
        }

    return {
        "criterion": f"max_deviation_percent < {max_deviation_percent}%",
        "reference_mode": reference_mode,
        "timepoint_count": len(measurements),
        "labels": [str(item.get("label", f"t{i + 1}")) for i, item in enumerate(measurements)],
        "passed": all_passed,
        "bands": band_reports,
    }


def calibrate_raw_image(
    raw_path: str | Path,
    output_dir: str | Path,
    *,
    models: Mapping[str, Mapping[str, Any]],
    camera_config: dict[str, Any] | None = None,
    survey_metadata: dict[str, Any] | None = None,
    before_dns: Mapping[str, float] | None = None,
    after_dns: Mapping[str, float] | None = None,
) -> dict[str, Any]:
    """Decode RAW, extract RGN bands, run radiometric QA, apply reflectance models, and save float32 TIFF."""
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    mosaic, raw_meta = read_raw(raw_path, survey_metadata=survey_metadata)
    extraction = extract_rgn_bands(
        mosaic,
        camera_config=camera_config,
        survey_metadata=survey_metadata,
    )
    raw_bands = extraction["bands"]
    qa_report = check_radiometric_quality(raw_bands, before_dns=before_dns, after_dns=after_dns)
    calibrated = apply_reflectance_calibration(raw_bands, models, nodata=-9999.0)

    band_order = [b for b in ("red", "green", "nir") if b in calibrated]
    stack = np.stack([calibrated[b] for b in band_order], axis=0).astype(np.float32)

    tif_path = out_dir / f"{Path(raw_path).stem}_reflectance.tif"
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", NotGeoreferencedWarning)
        with rasterio.open(
            tif_path,
            "w",
            driver="GTiff",
            height=stack.shape[1],
            width=stack.shape[2],
            count=len(band_order),
            dtype="float32",
            crs=None,
            transform=Affine.identity(),
            nodata=-9999.0,
            compress="deflate",
        ) as dst:
            dst.write(stack)
            for idx, name in enumerate(band_order, 1):
                dst.set_band_description(idx, name)
            dst.update_tags(
                units="surface_reflectance",
                band_order=",".join(band_order),
                source_file=str(raw_meta.get("source", "")),
            )

    report = {
        "source_file": raw_meta.get("source"),
        "output_tif": str(tif_path),
        "band_order": band_order,
        "units": "surface_reflectance",
        "models": {k: dict(v) for k, v in models.items()},
        "quality_check": qa_report,
    }
    report_path = out_dir / f"{Path(raw_path).stem}_reflectance_report.json"
    report_path.write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    report["report_path"] = str(report_path)
    return report
