"""Between-session stability metrics and pass/fail logic.

Deviation definition used in this project (documented in the report):
    relative range = (max - min) / |mean| * 100 %   over the three sessions.
NDVI difference = max(NDVI) - min(NDVI) over the three sessions.
"""
from __future__ import annotations

from typing import Dict, List, Optional, Tuple

EPS = 1e-9


def summary(values: List[Optional[float]]) -> Dict[str, Optional[float]]:
    v = [x for x in values if x is not None]
    if not v:
        return {"mean": None, "min": None, "max": None, "n": 0}
    return {"mean": sum(v) / len(v), "min": min(v), "max": max(v), "n": len(v)}


def relative_range_pct(values: List[Optional[float]], n_required: int = 3) -> Tuple[Optional[float], Optional[str]]:
    """(max-min)/|mean|*100 if all ``n_required`` values exist and mean != 0."""
    if len(values) < n_required or any(x is None for x in values):
        return None, "INCOMPLETE"
    s = summary(values)
    if abs(s["mean"]) < EPS:
        return None, "MEAN_ZERO_UNDEFINED"
    return (s["max"] - s["min"]) / abs(s["mean"]) * 100.0, None


def max_minus_min(values: List[Optional[float]], n_required: int = 3) -> Tuple[Optional[float], Optional[str]]:
    if len(values) < n_required or any(x is None for x in values):
        return None, "INCOMPLETE"
    return max(values) - min(values), None


def status(value: Optional[float], threshold: float, blocked: bool = False,
           extra_condition: Optional[bool] = True) -> str:
    """PASS / FAIL / INCOMPLETE / BLOCKED."""
    if blocked:
        return "BLOCKED"
    if value is None:
        return "INCOMPLETE"
    if extra_condition is None:
        return "INCOMPLETE"
    return "PASS" if (value < threshold and extra_condition) else "FAIL"
