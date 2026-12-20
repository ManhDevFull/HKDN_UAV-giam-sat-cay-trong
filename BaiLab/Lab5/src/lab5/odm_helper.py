"""Hỗ trợ sinh lệnh chạy OpenDroneMap (có GCP & không GCP) và phân tích báo cáo chất lượng ghép + sai số GCP."""
from __future__ import annotations

import csv
import json
import math
from pathlib import Path
from typing import Any, Dict, List, Optional


def build_odm_commands(root: Path, use_gcp: bool = False, output_dir: str = "outputs") -> str:
    """Sinh lệnh Docker OpenDroneMap chuẩn để ghép ảnh đã hiệu chỉnh (không cần gõ tay)."""
    odm_dir = (root / output_dir / "odm").resolve()
    run_tag = "with_gcp" if use_gcp else "no_gcp"
    gcp_flag = " --gcp /datasets/code/gcp_list.txt" if use_gcp else ""
    return (
        f'docker run -ti --rm -v "{odm_dir}:/datasets" opendronemap/odm '
        f'--project-path /datasets {run_tag} '
        f'--orthophoto-resolution 0.5 --radiometric-calibration none --skip-3dmodel{gcp_flag}'
    )


def parse_odm_stats(odm_run_dir: Path) -> Optional[Dict[str, Any]]:
    """Đọc file odm_report/stats.json của OpenDroneMap nếu đã ghép xong."""
    stats_path = odm_run_dir / "odm_report" / "stats.json"
    if not stats_path.exists():
        return None
    with open(stats_path, encoding="utf-8") as f:
        data = json.load(f)
    rec = data.get("reconstruction_statistics", {})
    gps_err = data.get("gps_errors", {})
    gcp_err = data.get("gcp_errors", {})
    total_imgs = int(
        rec.get("initial_shots_count")
        or data.get("processing_statistics", {}).get("images_count", 0)
        or 0
    )
    reconstructed = int(
        rec.get("reconstructed_shots_count")
        or rec.get("reconstructed_images_count")
        or 0
    )
    used_ratio = (reconstructed / total_imgs) if total_imgs > 0 else None
    return {
        "stats_file": str(stats_path),
        "total_images": total_imgs,
        "reconstructed_images": reconstructed,
        "used_image_ratio_pct": round(used_ratio * 100.0, 2) if used_ratio is not None else None,
        "components": rec.get("components"),
        "area_m2": round(float(data.get("processing_statistics", {}).get("area", 0.0)), 2)
        if data.get("processing_statistics", {}).get("area") is not None
        else None,
        "average_gsd_cm": round(float(data.get("odm_processing_statistics", {}).get("average_gsd", 0.0)), 4)
        if data.get("odm_processing_statistics", {}).get("average_gsd") is not None
        else None,
        "reprojection_error_px": round(float(rec.get("reprojection_error_pixels", 0.0)), 3)
        if rec.get("reprojection_error_pixels") is not None
        else None,
        "gps_avg_error_m": round(float(gps_err.get("average_error", 0.0)), 4)
        if gps_err.get("average_error") is not None
        else None,
        "gps_rmse_m": round(float(gps_err.get("ce90", 0.0)), 4) if gps_err.get("ce90") is not None else None,
        "gcp_rmse_m": round(float(gcp_err.get("average_error", 0.0)), 4)
        if gcp_err.get("average_error") is not None
        else None,
    }


def evaluate_gcp_accuracy(gcp_csv: Path) -> Dict[str, Any]:
    """Tính sai số RMSE định vị trước (không GCP) và sau (có GCP) từ data/gcp/gcp_points.csv."""
    if not gcp_csv.exists():
        return {"status": "MISSING_FILE", "count": 0, "rmse_no_gcp_m": None, "rmse_with_gcp_m": None, "points": []}
    rows: List[Dict[str, Any]] = []
    err_no: List[float] = []
    err_with: List[float] = []
    with open(gcp_csv, encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            eno = (r.get("error_no_gcp_m") or "").strip()
            ew = (r.get("error_with_gcp_m") or "").strip()
            if eno:
                err_no.append(float(eno))
            if ew:
                err_with.append(float(ew))
            rows.append(r)

    def _rmse(vals: List[float]) -> Optional[float]:
        return round(math.sqrt(sum(v * v for v in vals) / len(vals)), 4) if vals else None

    rmse_no = _rmse(err_no)
    rmse_with = _rmse(err_with)
    improvement_pct = (
        round((rmse_no - rmse_with) / rmse_no * 100.0, 1)
        if (rmse_no is not None and rmse_with is not None and rmse_no > 0)
        else None
    )
    return {
        "status": "COMPUTED" if (rmse_no is not None or rmse_with is not None) else "PENDING_MEASUREMENTS",
        "count": len(rows),
        "measured_no_gcp": len(err_no),
        "measured_with_gcp": len(err_with),
        "rmse_no_gcp_m": rmse_no,
        "rmse_with_gcp_m": rmse_with,
        "improvement_pct": improvement_pct,
        "points": rows,
    }
