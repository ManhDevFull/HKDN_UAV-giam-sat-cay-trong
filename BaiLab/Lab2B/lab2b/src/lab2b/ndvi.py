"""NDVI (raw-DN NDVI for comparison, and relative NDVI from relative reflectance)."""
from __future__ import annotations

import math
from typing import Optional, Tuple


def ndvi(nir: Optional[float], red: Optional[float]) -> Tuple[Optional[float], Optional[str]]:
    """(NIR - Red) / (NIR + Red). Returns (None, qc_code) when undefined."""
    if nir is None or red is None:
        return None, "MISSING_INPUT"
    den = nir + red
    if not math.isfinite(den) or den == 0:
        return None, "ZERO_DENOMINATOR"
    return (nir - red) / den, None
