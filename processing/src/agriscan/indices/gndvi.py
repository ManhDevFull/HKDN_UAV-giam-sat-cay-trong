"""GNDVI (Green Normalized Difference Vegetation Index) on registered linear Green/NIR bands (M4.2)."""

from __future__ import annotations

import numpy as np

GNDVI_NODATA = -9999.0


def calculate_gndvi(
    green: np.ndarray,
    nir: np.ndarray,
    *,
    valid_mask: np.ndarray | None = None,
    nodata: float = GNDVI_NODATA,
    epsilon: float = 1e-12,
) -> np.ndarray:
    """Compute GNDVI = (NIR - Green) / (NIR + Green), sensitive to chlorophyll concentration.

    Invalid, negative, masked, or zero-denominator pixels retain ``nodata``.
    """
    green_values = np.asarray(np.ma.filled(np.ma.asarray(green, dtype=np.float32), np.nan))
    nir_values = np.asarray(np.ma.filled(np.ma.asarray(nir, dtype=np.float32), np.nan))
    if green_values.shape != nir_values.shape:
        raise ValueError("Green and NIR must have the same shape and registered geometry")
    if epsilon < 0 or not np.isfinite(epsilon):
        raise ValueError("epsilon must be finite and non-negative")

    denominator = np.add(green_values, nir_values, dtype=np.float64)
    valid = (
        np.isfinite(green_values)
        & np.isfinite(nir_values)
        & (green_values >= 0)
        & (nir_values >= 0)
        & (denominator > epsilon)
    )
    if valid_mask is not None:
        if np.shape(valid_mask) != valid.shape:
            raise ValueError("valid_mask must have the same shape as Green/NIR")
        valid &= np.asarray(valid_mask, dtype=bool)

    result = np.full(green_values.shape, nodata, dtype=np.float32)
    np.divide(
        np.subtract(nir_values, green_values, dtype=np.float64),
        denominator,
        out=result,
        where=valid,
    )
    result[valid] = np.clip(result[valid], -1.0, 1.0)
    return result


compute_gndvi = calculate_gndvi
