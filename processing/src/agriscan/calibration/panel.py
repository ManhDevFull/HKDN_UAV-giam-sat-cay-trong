"""Phương án B. ROI coordinates are full-resolution RAW x,y,width,height."""
import argparse
import csv
import hashlib
from pathlib import Path

import numpy as np

from agriscan.io.raw_reader import read_raw
from processing.images import pair_jpegs, read_jpeg_metadata
from processing.raw import split_bayer_channels


def region(mosaic, roi):
    if not isinstance(roi, (list, tuple)) or len(roi) != 4 or any(type(n) is not int for n in roi):
        raise ValueError("Expected white_roi [x,y,width,height] in RAW pixels")
    x, y, w, h = roi
    if min(x, y) < 0 or min(w, h) < 2 or x+w > mosaic.shape[1] or y+h > mosaic.shape[0]:
        raise ValueError("White ROI empty or outside RAW")
    return slice(y, y+h), slice(x, x+w)


def exposure_qc(mosaic, info, roi, max_dn=None, saturation_dn=None):
    if info.get("cfa_pattern") != "RGGB":
        raise ValueError("Expected RGGB Bayer mosaic")
    ys, xs = region(mosaic, roi)
    white = info["white_level"] if max_dn is None else max_dn
    saturation = white if saturation_dn is None else saturation_dn
    if not 0 < saturation <= white <= info["white_level"]:
        raise ValueError("Invalid DN limits")
    # Use native samples, including both greens. Never average away a clipped pixel.
    samples = []
    for dy, dx in [(0, 0), (0, 1), (1, 0), (1, 1)]:
        samples.append(mosaic[ys.start+(dy-ys.start)%2:ys.stop:2,
                              xs.start+(dx-xs.start)%2:xs.stop:2].ravel())
    r, g1, g2, n = samples
    rows = []
    for band, pixels in (("red", r), ("green", np.concatenate((g1, g2))), ("nir", n)):
        high = int(np.count_nonzero(pixels >= .8 * white))
        clipped = int(np.count_nonzero(pixels >= saturation))
        reason = "saturation" if clipped else "DN >= 80%" if high else ""
        if not pixels.any():
            reason = "no signal"
        rows.append(dict(band=band, max_dn=white, saturation_dn=saturation, count=pixels.size,
                         p99=float(np.percentile(pixels, 99)), ge80=high, ge80_ratio=high/pixels.size,
                         saturated=clipped, saturated_ratio=clipped/pixels.size,
                         status="FAIL" if reason else "PASS", reason=reason))
    return rows


def main():
    parser = argparse.ArgumentParser(description="White ROI QC for Survey3W RGN RAW")
    parser.add_argument("raw", nargs="+", type=Path)
    parser.add_argument("--roi", nargs=4, type=int, required=True)
    parser.add_argument("--max-dn", type=int)
    parser.add_argument("--saturation-dn", type=int)
    parser.add_argument("--csv", type=Path, required=True)
    args = parser.parse_args()
    rows = []
    for path in args.raw:
        try:
            if path.suffix.lower() != ".raw":
                raise ValueError("Expected Survey3 RAW")
            data, info = read_raw(path)
            for row in exposure_qc(data, info, args.roi, args.max_dn, args.saturation_dn):
                rows.append(dict(file=str(path), roi=str(args.roi), **row))
        except (ValueError, OSError, RuntimeError) as exc:
            rows.append(dict(file=str(path), roi=str(args.roi), status="FAIL", reason=str(exc)))
    with args.csv.open("x", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(dict.fromkeys(k for row in rows for k in row)))
        writer.writeheader()
        writer.writerows(rows)
    return int(any(row["status"] == "FAIL" for row in rows))


def check_capture(capture, signature, shape):
    if (capture.get("model") != "Survey3W_RGN" or
            (capture.get("height"), capture.get("width")) != shape or
            not capture.get("datetime_original") or not capture.get("iso") or not capture.get("exposure_seconds")):
        raise ValueError("Need matching Survey3W_RGN JPG with date, ISO and shutter")
    current = (capture["datetime_original"][:10], capture["iso"], capture["exposure_seconds"])
    if signature and current != signature:
        raise ValueError("Date, ISO or shutter differs from dark frame")
    return current


def reference(root, metadata, corrector, qc):
    spec = metadata.get("calibration_target") or {}
    paths = {}
    for key in ("dark", "before", "after"):
        if key == "after" and not spec.get(key):
            continue
        name = spec.get(key)
        if not isinstance(name, str) or not name:
            raise ValueError(f"Missing calibration_target.{key}")
        path = (root / name).resolve()
        if not path.is_relative_to(root.resolve()) or path.suffix.lower() != ".raw" or not path.is_file():
            raise ValueError(f"Invalid calibration_target.{key}: {name}")
        paths[key] = path
    jpegs = [p for folder in {p.parent for p in paths.values()} for p in folder.iterdir()
             if p.suffix.lower() in (".jpg", ".jpeg")]
    pairs, _, _ = pair_jpegs(list(paths.values()), jpegs)
    signature = None
    gains = []
    qc["frames"] = {}
    hashes = set()
    for key, path in paths.items():
        if path not in pairs:
            raise ValueError(f"{key}: missing or ambiguous paired JPG")
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        if digest in hashes:
            raise ValueError("Duplicate dark/reference frames")
        hashes.add(digest)
        mosaic, info = read_raw(path, survey_metadata=metadata)
        if info["cfa_pattern"] != "RGGB":
            raise ValueError("Reference must be RGGB")
        capture = read_jpeg_metadata(pairs[path])
        signature = check_capture(capture, signature, mosaic.shape)
        frame = qc["frames"][key] = dict(raw=spec[key], sha256=digest, exposure=signature)
        channels = split_bayer_channels(mosaic)
        if key == "dark":
            offsets = {k: float(v.mean()) for k, v in channels.items()}
            frame["dark_dn"] = offsets
            if not mosaic.any() or np.any(mosaic >= info["white_level"]):
                raise ValueError("Empty or saturated dark frame")
            continue
        roi = spec.get(key + "_roi", spec.get("white_roi"))
        frame["roi"] = roi
        rows = exposure_qc(mosaic, info, roi, spec.get("max_dn"), spec.get("saturation_dn"))
        frame["qc"] = rows
        if any(row["status"] == "FAIL" for row in rows):
            raise ValueError(f"{key}: white ROI FAIL (80% limit, saturation or no signal)")
        planes = {k: v.astype(np.float32) - offsets[k] for k, v in channels.items()}
        native = dict(info, decoder="mapir-survey3-packed12", pattern="RGGB", black_level_source="dark")
        corrected, result = corrector.apply(planes, native, capture)
        if not all(result["correction"][k] for k in ("exposure_normalized", "factory_flat_applied")):
            raise ValueError("Unsupported exposure/ISO or missing lens correction")
        ys, xs = region(mosaic, roi)
        means = {}
        for k, (dy, dx) in zip(("R", "G1", "G2", "B"), ((0,0), (0,1), (1,0), (1,1))):
            patch = corrected[k][(ys.start+1-dy)//2:(ys.stop+1-dy)//2,
                                 (xs.start+1-dx)//2:(xs.stop+1-dx)//2]
            means[k] = float(patch.mean())
        if any(not np.isfinite(v) or v <= 0 for v in means.values()):
            raise ValueError(f"{key}: nonpositive white minus dark")
        frame["white_signal"] = means
        gains.append({k: 1/v for k, v in means.items()})
    gain = {k: sum(g[k] for g in gains)/len(gains) for k in offsets}
    qc.update(status="PASS", gain=gain, units="relative_signal")
    return offsets, gain, signature


if __name__ == "__main__":
    raise SystemExit(main())
