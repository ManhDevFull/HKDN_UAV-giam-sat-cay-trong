"""Tính bản đồ NDVI tương đối & sàng lọc ứng viên bất thường (Phương án B — sàng lọc, không chẩn đoán)."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np
from PIL import Image

try:
    import tifffile
except ImportError:
    tifffile = None


def compute_relative_indices_from_tiff(tiff_path: Path, scale: float = 10000.0) -> Dict[str, np.ndarray]:
    """Đọc ảnh TIFF đa kênh (Red, Green, NIR) và tính NDVI_tương_đối + GNDVI_tương_đối."""
    if tifffile is not None:
        arr = tifffile.imread(tiff_path)
    else:
        with Image.open(tiff_path) as im:
            arr = np.asarray(im)
        if arr.dtype == np.uint8 and scale == 10000.0:
            scale = 255.0
    if arr.ndim != 3:
        raise ValueError(f"Ảnh {tiff_path.name} phải có 3 chiều (H, W, C) hoặc (C, H, W), nhận {arr.shape}.")
    # Tự xử lý cả (H, W, C) lẫn (C, H, W)
    if arr.shape[0] in (3, 4) and arr.shape[2] not in (3, 4):
        arr = np.transpose(arr, (1, 2, 0))
    r = arr[:, :, 0].astype(np.float32) / scale
    g = arr[:, :, 1].astype(np.float32) / scale
    nir = arr[:, :, 2].astype(np.float32) / scale
    valid = (r + nir) > 1e-4
    if arr.shape[2] >= 4:
        valid = valid & (arr[:, :, 3] > 0)

    ndvi = np.full(r.shape, np.nan, dtype=np.float32)
    gndvi = np.full(r.shape, np.nan, dtype=np.float32)
    ndvi[valid] = (nir[valid] - r[valid]) / (nir[valid] + r[valid])
    g_valid = valid & ((g + nir) > 1e-4)
    gndvi[g_valid] = (nir[g_valid] - g[g_valid]) / (nir[g_valid] + g[g_valid])
    return {"ndvi": ndvi, "gndvi": gndvi, "valid": valid}


def analyze_orthomosaic_ndvi(
    ortho_path: Path,
    out_dir: Path,
    scale: float = 10000.0,
    vmin: float = -0.10,
    vmax: float = 0.60,
    grid_rows: int = 5,
    grid_cols: int = 5,
    z_threshold: float = -1.5,
) -> Dict[str, Any]:
    """Tính bản đồ NDVI tương đối, vẽ hình màu RdYlGn và xuất danh sách ô sàng lọc bất thường (cho Lab 6)."""
    out_dir.mkdir(parents=True, exist_ok=True)
    idx = compute_relative_indices_from_tiff(ortho_path, scale=scale)
    ndvi = idx["ndvi"]
    gndvi = idx["gndvi"]
    valid = idx["valid"]
    valid_vals = ndvi[valid]
    if valid_vals.size == 0:
        raise ValueError(f"Không có pixel hợp lệ trong {ortho_path}.")

    mean_ndvi = float(np.mean(valid_vals))
    std_ndvi = float(np.std(valid_vals))
    p10, p50, p90 = [float(x) for x in np.percentile(valid_vals, [10, 50, 90])]
    valid_ratio = float(np.mean(valid) * 100.0)

    # Sàng lọc tương đối theo lưới ô (grid_rows x grid_cols) — gắn nhãn rõ relative_signal, KHÔNG chẩn đoán bệnh
    h, w = ndvi.shape
    cell_h, cell_w = max(1, h // grid_rows), max(1, w // grid_cols)
    alerts: List[Dict[str, Any]] = []
    alert_idx = 1
    for r_i in range(grid_rows):
        for c_i in range(grid_cols):
            sub = ndvi[r_i * cell_h:(r_i + 1) * cell_h, c_i * cell_w:(c_i + 1) * cell_w]
            sub_v = sub[np.isfinite(sub)]
            if sub_v.size < 20:
                continue
            c_mean = float(np.mean(sub_v))
            z_score = (c_mean - mean_ndvi) / max(std_ndvi, 1e-6)
            if z_score <= z_threshold:
                prio = "HIGH" if z_score <= -2.0 else "MEDIUM"
                alerts.append({
                    "alert_id": f"A{alert_idx:03d}",
                    "unit_id": f"G{r_i+1}C{c_i+1}",
                    "px_center_x": int((c_i + 0.5) * cell_w),
                    "px_center_y": int((r_i + 0.5) * cell_h),
                    "relative_signal": round(c_mean, 4),
                    "z_score": round(z_score, 2),
                    "priority": prio,
                    "status": "PENDING_FIELD_CHECK",
                    "note": "Sàng lọc tín hiệu NDVI tương đối thấp hơn mặt bằng khu vực — cần kiểm tra thực địa (không chẩn đoán).",
                })
                alert_idx += 1

    # Lưu bản đồ NDVI màu RdYlGn
    map_png = out_dir / "ndvi_relative_map.png"
    fig, ax = plt.subplots(figsize=(10, 8), dpi=180)
    im = ax.imshow(ndvi, cmap="RdYlGn", vmin=vmin, vmax=vmax)
    ax.set_title(f"BẢN ĐỒ NDVI TƯƠNG ĐỐI (PHƯƠNG ÁN B) — {ortho_path.name}", fontsize=11.5, fontweight="bold")
    ax.axis("off")
    cbar = fig.colorbar(im, ax=ax, fraction=0.045, pad=0.02)
    cbar.set_label("NDVI tương đối (relative_signal)", fontsize=10)
    fig.tight_layout()
    fig.savefig(map_png, bbox_inches="tight")
    plt.close(fig)

    # Xuất danh sách ứng viên sàng lọc CSV cho Lab 6
    alerts_csv = out_dir / "screening_alerts_for_lab6.csv"
    fieldnames = ["alert_id", "unit_id", "px_center_x", "px_center_y", "relative_signal", "z_score", "priority", "status", "note"]
    with open(alerts_csv, "w", encoding="utf-8-sig", newline="") as f:
        w_csv = csv.DictWriter(f, fieldnames=fieldnames)
        w_csv.writeheader()
        w_csv.writerows(alerts)

    stats = {
        "source_file": str(ortho_path),
        "reference_type": "tu-che",
        "signal_type": "relative_signal",
        "disclaimer": "Hệ thống sàng lọc dựa trên tín hiệu tương đối, KHÔNG phải chẩn đoán bệnh cây.",
        "shape": [int(h), int(w)],
        "valid_pixel_ratio_pct": round(valid_ratio, 2),
        "ndvi_relative_mean": round(mean_ndvi, 4),
        "ndvi_relative_std": round(std_ndvi, 4),
        "ndvi_relative_p10": round(p10, 4),
        "ndvi_relative_p50": round(p50, 4),
        "ndvi_relative_p90": round(p90, 4),
        "gndvi_relative_mean": round(float(np.nanmean(gndvi)), 4) if np.any(np.isfinite(gndvi)) else None,
        "screening_alert_count": len(alerts),
        "ndvi_map_png": str(map_png),
        "alerts_csv": str(alerts_csv),
    }
    with open(out_dir / "ndvi_stats.json", "w", encoding="utf-8") as f:
        json.dump(stats, f, ensure_ascii=False, indent=2)
    return stats
