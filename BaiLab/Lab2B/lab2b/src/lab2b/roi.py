"""ROI loading and per-band statistics."""
from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Tuple

import numpy as np
import yaml

from .raw_reader import cfa_pixels

ROI_TYPES = ("white_panel", "gray_panel", "fresh_plant", "stable_object")
Box = Tuple[int, int, int, int]


def load_rois(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f)
    for cap, rois in cfg["captures"].items():
        for t in ROI_TYPES:
            if t not in rois:
                raise ValueError(f"MISSING_ROI: {cap} has no {t}")
            x0, y0, x1, y1 = rois[t]
            if not (0 <= x0 < x1 <= 4000 and 0 <= y0 < y1 <= 3000):
                raise ValueError(f"BAD_ROI: {cap}/{t} = {rois[t]}")
    return cfg


def pixel_stats(values: np.ndarray, sat_min: int | None) -> Dict[str, float]:
    """mean, median, min, max, std (population), pixel_count, n_saturated."""
    v = values.astype(np.float64)
    return {
        "mean": float(v.mean()),
        "median": float(np.median(v)),
        "min": float(v.min()),
        "max": float(v.max()),
        "std": float(v.std()),
        "pixel_count": int(v.size),
        "n_saturated": int((values >= sat_min).sum()) if sat_min is not None else None,
    }


def roi_band_stats(mosaic: np.ndarray, box: Box, cfa: str, sat_min: int | None) -> Dict[str, float]:
    return pixel_stats(cfa_pixels(mosaic, cfa, tuple(box)), sat_min)


def full_frame_box(mosaic: np.ndarray) -> Box:
    h, w = mosaic.shape
    return (0, 0, w, h)
