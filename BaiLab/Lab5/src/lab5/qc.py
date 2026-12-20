"""Kiểm tra chất lượng (QC) phơi sáng, dark frame, khóa ISO/Shutter và GPS cho Lab 5 (Phương án B)."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np

from .raw_reader import list_raw_jpg_pairs, read_jpg_exif, split_rgn_bands, unpack_survey3_raw12


def analyze_band_exposure(
    arr: np.ndarray,
    white_level: int = 3947,
    limit_frac: float = 0.80,
    sat_dn: int = 3940,
) -> Dict[str, Any]:
    """Tính thống kê phơi sáng cho 1 kênh DN."""
    limit_dn = white_level * limit_frac
    pct_over80 = float(np.mean(arr >= limit_dn) * 100.0)
    pct_sat = float(np.mean(arr >= sat_dn) * 100.0)
    p99 = float(np.percentile(arr, 99))
    if pct_sat > 0.0:
        qc = "FAIL_CLIPPED"
    elif pct_over80 > 0.0:
        qc = "WARN_>80%"
    else:
        qc = "PASS"
    return {
        "mean_dn": round(float(np.mean(arr)), 2),
        "p99_dn": round(p99, 1),
        "max_dn": int(np.max(arr)),
        "percent_over_80": round(pct_over80, 3),
        "percent_clipped": round(pct_sat, 3),
        "qc": qc,
    }


def is_dark_frame(mosaic: np.ndarray) -> bool:
    """Nhận diện tự động ảnh đậy nắp ống kính (Mean < 30 DN và Max < 200 DN)."""
    return float(np.mean(mosaic)) < 30.0 and int(np.max(mosaic)) < 200


def check_exposure_folder(
    target: Path,
    roi: Optional[Tuple[int, int, int, int]] = None,
    white_level: int = 3947,
    limit_frac: float = 0.80,
    sat_dn: int = 3940,
    csv_out: Optional[Path] = None,
) -> List[Dict[str, Any]]:
    """Kiểm tra cháy sáng RAW 12-bit trên toàn thư mục hoặc 1 file .RAW (trước phiên chụp chính thức)."""
    pairs = [(target, None)] if target.is_file() else list_raw_jpg_pairs(target)
    if target.is_file():
        from .raw_reader import find_companion_jpg
        pairs = [(target, find_companion_jpg(target))]

    records: List[Dict[str, Any]] = []
    for rp, jp in pairs:
        mosaic = unpack_survey3_raw12(rp)
        dark_flag = is_dark_frame(mosaic)
        if roi is not None:
            x0, y0, x1, y1 = roi
            x0, y0 = x0 - (x0 % 2), y0 - (y0 % 2)
            sub = mosaic[y0:y1, x0:x1]
        else:
            sub = mosaic
        bands = split_rgn_bands(sub)
        exif = read_jpg_exif(jp) if jp is not None else {}
        for bname, key in (("Red", "red"), ("Green", "green_max"), ("NIR", "nir")):
            st = analyze_band_exposure(bands[key], white_level=white_level, limit_frac=limit_frac, sat_dn=sat_dn)
            records.append({
                "file": rp.name,
                "jpg": jp.name if jp else "",
                "kind": "DARK" if dark_flag else "SCENE",
                "shutter": exif.get("shutter_str", "?"),
                "iso": exif.get("iso", "?"),
                "gps_status": exif.get("gps_status", "THIEU_GPS"),
                "band": bname,
                **st,
            })

    if csv_out is not None and records:
        csv_out.parent.mkdir(parents=True, exist_ok=True)
        with open(csv_out, "w", encoding="utf-8-sig", newline="") as f:
            w = csv.DictWriter(f, fieldnames=list(records[0].keys()))
            w.writeheader()
            w.writerows(records)
    return records


def validate_lab5_dataset(root: Path, cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Kiểm tra toàn vẹn đầu vào Lab 5: ảnh calibration (dark + tấm trắng), ảnh survey, khóa phơi sáng, GPS."""
    paths = cfg.get("paths", {})
    data_root = root / paths.get("data_dir", "data")
    out_root = root / paths.get("output_dir", "outputs")
    cal_dir = data_root / "calibration"
    srv_dir = data_root / "survey"
    cal_pairs = list_raw_jpg_pairs(cal_dir)
    srv_pairs = list_raw_jpg_pairs(srv_dir)

    cam = cfg["camera"]
    wl = int(cam.get("effective_white_level", 3947))
    sat_dn = int(cam.get("saturation_dn", 3940))
    lim_frac = float(cam.get("exposure_limit_frac", 0.80))

    issues: List[Dict[str, str]] = []
    cal_summary: List[Dict[str, Any]] = []
    srv_summary: List[Dict[str, Any]] = []
    dark_files: List[str] = []
    white_files: List[str] = []
    settings_seen = set()
    gps_bad_files: List[str] = []
    sat_bad_files: List[str] = []

    if not cal_pairs:
        issues.append({"severity": "ERROR", "code": "NO_CALIBRATION_IMAGES", "message": "Chưa có ảnh hiệu chỉnh (dark + tấm trắng) trong data/calibration/."})
    if not srv_pairs:
        issues.append({"severity": "ERROR", "code": "NO_SURVEY_IMAGES", "message": "Chưa có ảnh khảo sát lưới đi bộ trong data/survey/."})

    for group, pairs, bucket in [("calibration", cal_pairs, cal_summary), ("survey", srv_pairs, srv_summary)]:
        for rp, jp in pairs:
            mosaic = unpack_survey3_raw12(rp)
            dark_flag = is_dark_frame(mosaic)
            exif = read_jpg_exif(jp) if jp else {}
            if exif.get("shutter_str") and exif.get("iso") is not None:
                settings_seen.add((exif["shutter_str"], exif["iso"]))
            if not dark_flag and exif.get("gps_status") != "HOP_LE":
                gps_bad_files.append(rp.name)

            bands = split_rgn_bands(mosaic)
            st_r = analyze_band_exposure(bands["red"], wl, lim_frac, sat_dn)
            st_g = analyze_band_exposure(bands["green_max"], wl, lim_frac, sat_dn)
            st_n = analyze_band_exposure(bands["nir"], wl, lim_frac, sat_dn)
            max_sat = max(st_r["percent_clipped"], st_g["percent_clipped"], st_n["percent_clipped"])
            max_o80 = max(st_r["percent_over_80"], st_g["percent_over_80"], st_n["percent_over_80"])
            if not dark_flag and max_sat > 0.0:
                sat_bad_files.append(rp.name)

            if group == "calibration":
                if dark_flag:
                    dark_files.append(rp.name)
                else:
                    white_files.append(rp.name)

            bucket.append({
                "file": rp.name,
                "jpg": jp.name if jp else "",
                "is_dark": dark_flag,
                "datetime": exif.get("datetime", "?"),
                "shutter": exif.get("shutter_str", "?"),
                "iso": exif.get("iso"),
                "gps_lat": exif.get("gps_lat"),
                "gps_lon": exif.get("gps_lon"),
                "gps_status": exif.get("gps_status", "THIEU_GPS"),
                "p99_red": st_r["p99_dn"],
                "p99_green": st_g["p99_dn"],
                "p99_nir": st_n["p99_dn"],
                "max_over80_pct": max_o80,
                "max_clipped_pct": max_sat,
                "qc": "DARK_OK" if dark_flag else ("FAIL_CLIPPED" if max_sat > 0 else ("WARN_>80%" if max_o80 > 0 else "PASS")),
            })

    if cal_pairs and not dark_files:
        issues.append({"severity": "ERROR", "code": "MISSING_DARK_FRAME", "message": "Thiếu ảnh đậy nắp ống kính (dark frame) trong data/calibration/."})
    if cal_pairs and not white_files:
        issues.append({"severity": "ERROR", "code": "MISSING_WHITE_PANEL", "message": "Thiếu ảnh tấm tham chiếu trắng trong data/calibration/."})
    if len(settings_seen) > 1:
        issues.append({"severity": "ERROR", "code": "INCONSISTENT_EXPOSURE", "message": f"Không khóa cố định phơi sáng: phát hiện nhiều cặp (Shutter, ISO) = {sorted(settings_seen)}."})
    if gps_bad_files:
        issues.append({"severity": "WARNING", "code": "GPS_ANOMALY", "message": f"Có {len(gps_bad_files)} ảnh lỗi/thiếu GPS: {', '.join(gps_bad_files[:5])}."})
    if sat_bad_files:
        issues.append({"severity": "WARNING", "code": "SATURATED_IMAGES", "message": f"Có {len(sat_bad_files)} ảnh có pixel chạm trần bão hòa: {', '.join(sat_bad_files[:5])}."})

    ok = not any(i["severity"] == "ERROR" for i in issues)
    report = {
        "ok": ok,
        "status": "READY" if ok else ("NO_DATA" if not srv_pairs else "NEEDS_FIX"),
        "counts": {
            "calibration_total": len(cal_pairs),
            "dark_frames": len(dark_files),
            "white_panel_shots": len(white_files),
            "survey_shots": len(srv_pairs),
        },
        "exposure_settings_found": [list(x) for x in sorted(settings_seen)],
        "dark_files": dark_files,
        "white_files": white_files,
        "gps_bad_files": gps_bad_files,
        "sat_bad_files": sat_bad_files,
        "issues": issues,
        "calibration_images": cal_summary,
        "survey_images": srv_summary,
    }

    qc_dir = out_root / "qc"
    qc_dir.mkdir(parents=True, exist_ok=True)
    with open(qc_dir / "validation.json", "w", encoding="utf-8") as f:
        json.dump(report, f, ensure_ascii=False, indent=2)
    return report
