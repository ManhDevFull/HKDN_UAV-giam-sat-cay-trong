"""Standalone lab3_08 experiment. Inputs must use the same camera and settings."""
import argparse
import json
from pathlib import Path

import numpy as np
import yaml

from agriscan.calibration.panel import check_capture, exposure_qc
from agriscan.io.raw_reader import read_raw
from processing.images import read_jpeg_metadata
from processing.raw import split_bayer_channels


def compare(signals, calibration=None):
    matrices = {"before": np.eye(3)}
    if calibration is not None:
        if (calibration.get("filter") != "RGN" or not calibration.get("source", "").strip()
                or calibration.get("order") != ["red", "green", "nir"]):
            raise ValueError("Expected RGN correction matrix, source and red/green/nir order")
        matrix = np.asarray(calibration["matrix"], dtype=float)
        if matrix.shape != (3, 3) or not np.isfinite(matrix).all() or np.linalg.matrix_rank(matrix) != 3:
            raise ValueError("Invalid correction matrix")
        matrices["after"] = matrix
    result = {}
    for label, matrix in matrices.items():
        white = matrix @ signals["tam_trang"]
        if np.any(white <= 0):
            raise ValueError("Nonpositive white signal")
        rows = {}
        for key, signal in signals.items():
            r, g, n = (matrix @ signal) / white
            if min(r, g, n) < 0 or n+r <= 0:
                raise ValueError(f"{key}: invalid corrected signal")
            rows[key] = dict(red=r, green=g, nir=n, ndvi=(n-r)/(n+r))
        result[label] = rows
    return result


def run(folder, dark_jpg, calibration):
    cfg = json.loads((Path(__file__).resolve().parents[1] / "config/lab3_config.json").read_text())
    image = next(item for item in cfg["images"] if item["id"] == "lab3_08")
    raw, info = read_raw(folder / image["raw"])
    dark, dark_info = read_raw(folder / cfg["dark"]["raw"])
    if raw.shape != dark.shape or not dark.any() or dark_info["pixel_stats"]["saturated_pixels"]:
        raise ValueError("Invalid dark frame")
    sig = check_capture(read_jpeg_metadata(folder / image["jpg"]), None, raw.shape)
    check_capture(read_jpeg_metadata(dark_jpg), sig, dark.shape)
    offsets = {k: float(v.mean()) for k, v in split_bayer_channels(dark).items()}
    planes = split_bayer_channels(raw)
    signals = {}
    for key, boxes in image["rois"].items():
        samples = []
        for x, y, right, bottom in boxes:
            qc = exposure_qc(raw, info, [x, y, right-x, bottom-y],
                             cfg["camera"]["max_dn"], cfg["camera"]["saturation_dn"])
            if any(row["saturated"] or (key == "tam_trang" and row["ge80"]) for row in qc):
                raise ValueError(f"{key}: ROI exposure QC failed")
            if any(v % 2 for v in (x, y, right, bottom)):
                raise ValueError("ROI must align with Bayer cells")
            patch = {k: v[y//2:bottom//2, x//2:right//2].astype(float) - offsets[k]
                     for k, v in planes.items()}
            samples.append(np.stack([patch["R"], (patch["G1"]+patch["G2"])/2, patch["B"]]).reshape(3,-1))
        signals[key] = np.concatenate(samples, axis=1).mean(axis=1)
    return dict(image=image["raw"], experimental=True, units="relative_signal", dark=cfg["dark"]["raw"],
                dark_dn=offsets, capture=sig, calibration=calibration,
                status="experimental" if calibration else "baseline_only_missing_matrix",
                **compare(signals, calibration))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--dark-jpg", type=Path, required=True)
    parser.add_argument("--calibration", type=Path)
    args = parser.parse_args()
    try:
        params = yaml.safe_load(args.calibration.read_text())["calibration"]["crosstalk"] if args.calibration else None
        print(json.dumps(run(args.folder, args.dark_jpg, params), indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, yaml.YAMLError) as exc:
        parser.error(str(exc))
