"""Relative reflectance against the home-made white reference panel (Phương án B)."""
from __future__ import annotations

import math
from typing import Optional, Tuple

from .dark import subtract_dark


def relative_reflectance(dn_obj: Optional[float], dn_dark: Optional[float],
                         dn_white: Optional[float]) -> Tuple[Optional[float], Optional[str]]:
    """R = (DN_obj - DN_dark) / (DN_white - DN_dark).

    Returns (value, None) or (None, qc_code). No clamping to [0, 1].
    """
    if dn_dark is None:
        return None, "MISSING_DARK"
    if dn_obj is None or dn_white is None:
        return None, "MISSING_DN"
    num = subtract_dark(dn_obj, dn_dark)
    den = subtract_dark(dn_white, dn_dark)
    if den is None or not math.isfinite(den) or den <= 0:
        return None, "INVALID_WHITE_DENOMINATOR"
    return num / den, None
