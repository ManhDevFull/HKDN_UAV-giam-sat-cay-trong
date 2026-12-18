"""SAVI (Soil-Adjusted Vegetation Index) on registered linear Red/NIR bands (M4.2)."""

from __future__ import annotations

import numpy as np

SAVI_NODATA = -9999.0


def calculate_savi(
    red: np.ndarray,
    nir: np.ndarray,
    *,
    soil_factor: float = 0.5,
    valid_mask: np.ndarray | None = None,
    nodata: float = SAVI_NODATA,
    epsilon: float = 1e-12,
) -> np.ndarray:
    """Compute SAVI = ((NIR - Red) / (NIR + Red + L)) * (1 + L) to reduce bare-soil influence.

    Args:
        red: Registered 2D Red band array.
        nir: Registered 2D NIR band array.
        soil_factor: Soil brightness correction factor L in [0, 1] (default: 0.5).
        valid_mask: Optional boolean mask of valid pixels.
        nodata: Fill value for invalid pixels (default: -9999.0).
        epsilon: Minimum positive denominator threshold.
    """
    red_values = np.asarray(np.ma.filled(np.ma.asarray(red, dtype=np.float32), np.nan))
    nir_values = np.asarray(np.ma.filled(np.ma.asarray(nir, dtype=np.float32), np.nan))
    if red_values.shape != nir_values.shape:
        raise ValueError("Red and NIR must have the same shape and registered geometry")
    if not np.isfinite(soil_factor) or not 0.0 <= soil_factor <= 1.0:
        raise ValueError("soil_factor (L) must be finite and lie in [0.0, 1.0]")
    if epsilon < 0 or not np.isfinite(epsilon):
        raise ValueError("epsilon must be finite and non-negative")

    denominator = np.add(red_values, nir_values, dtype=np.float64) + float(soil_factor)
    valid = (
        np.isfinite(red_values)
        & np.isfinite(nir_values)
        & (red_values >= 0)
        & (nir_values >= 0)
        & ((np.add(red_values, nir_values, dtype=np.float64)) > epsilon)
        & (denominator > epsilon)
    )
    if valid_mask is not None:
        if np.shape(valid_mask) != valid.shape:
            raise ValueError("valid_mask must have the same shape as Red/NIR")
        valid &= np.asarray(valid_mask, dtype=bool)

    result = np.full(red_values.shape, nodata, dtype=np.float32)
    numerator = np.subtract(nir_values, red_values, dtype=np.float64) * (1.0 + float(soil_factor))
    np.divide(numerator, denominator, out=result, where=valid)
    result[valid] = np.clip(result[valid], -1.5, 1.5)
    return result


compute_savi = calculate_savi
