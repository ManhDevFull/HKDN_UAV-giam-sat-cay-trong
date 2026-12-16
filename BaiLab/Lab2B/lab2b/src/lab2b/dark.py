"""Dark-frame (lens cap) levels and dark subtraction."""
from __future__ import annotations

from typing import Optional


def subtract_dark(dn: Optional[float], dn_dark: Optional[float]) -> Optional[float]:
    """DN_corrected = DN - DN_dark. Returns None if either input is missing."""
    if dn is None or dn_dark is None:
        return None
    return dn - dn_dark
