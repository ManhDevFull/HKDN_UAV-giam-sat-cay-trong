"""Mô-đun phát hiện bất thường tương đối (M5) trên Orthomosaic thật và xuất danh sách kiểm chứng Lab 6."""
from __future__ import annotations

import csv
import json
import random
from pathlib import Path
from typing import Any, Dict, List

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches
import numpy as np
from PIL import Image

from .geo import pixel_to_lonlat, read_geotiff_meta


def compute_ndvi_from_ortho(ortho_path: Path) -> Dict[str, Any]:
    """Đọc Orthomosaic đa kênh (R, G, NIR [, Alpha]) và tính NDVI tương đối."""
    with Image.open(ortho_path) as im:
        arr = np.asarray(im)
    if arr.ndim != 3 or arr.shape[2] < 3:
        raise ValueError(f"Orthomosaic phải có >= 3 kênh (R, G, NIR), nhận shape={arr.shape}")
    scale = 255.0 if arr.dtype == np.uint8 else 10000.0
    r = arr[:, :, 0].astype(np.float32) / scale
    g = arr[:, :, 1].astype(np.float32) / scale
    nir = arr[:, :, 2].astype(np.float32) / scale
    valid = (r + nir) > 1e-4
    if arr.shape[2] >= 4:
        valid = valid & (arr[:, :, 3] > 0)

    ndvi = np.full(r.shape, np.nan, dtype=np.float32)
    ndvi[valid] = (nir[valid] - r[valid]) / (nir[valid] + r[valid])
    return {"ndvi": ndvi, "valid": valid, "shape": r.shape}


def detect_anomalies(
    ortho_path: Path,
    out_dir: Path,
    field_csv_path: Path,
    grid_rows: int = 10,
    grid_cols: int = 10,
    min_valid_pixel_ratio: float = 0.25,
    z_threshold_medium: float = -1.0,
    z_threshold_high: float = -1.8,
    non_alert_sample_size: int = 8,
    random_seed: int = 42,
    vmin: float = -0.10,
    vmax: float = 0.50,
    overwrite_field_template: bool = False,
) -> Dict[str, Any]:
    """Phân vùng theo lưới, tính z-score NDVI tương đối, xuất cảnh báo + mẫu đối chứng không cảnh báo."""
    out_dir.mkdir(parents=True, exist_ok=True)
    geo_meta = read_geotiff_meta(ortho_path)
    idx = compute_ndvi_from_ortho(ortho_path)
    ndvi = idx["ndvi"]
    valid = idx["valid"]
    h, w = ndvi.shape

    valid_vals = ndvi[valid]
    if valid_vals.size == 0:
        raise ValueError(f"Không có pixel hợp lệ trong {ortho_path}")

    # Thống kê toàn vùng (dùng median + MAD hoặc mean + std theo từng ô hợp lệ)
    cell_h = max(1, h // grid_rows)
    cell_w = max(1, w // grid_cols)
    units: List[Dict[str, Any]] = []
    unit_idx = 1
    for r_i in range(grid_rows):
        for c_i in range(grid_cols):
            y0, y1 = r_i * cell_h, min(h, (r_i + 1) * cell_h)
            x0, x1 = c_i * cell_w, min(w, (c_i + 1) * cell_w)
            sub_v = valid[y0:y1, x0:x1]
            v_ratio = float(np.mean(sub_v))
            if v_ratio < min_valid_pixel_ratio:
                continue
            sub_ndvi = ndvi[y0:y1, x0:x1][sub_v]
            cx = (x0 + x1) / 2.0
            cy = (y0 + y1) / 2.0
            lon, lat = pixel_to_lonlat(cx, cy, geo_meta)
            units.append({
                "unit_id": f"U{unit_idx:03d}",
                "grid_cell": f"R{r_i+1}C{c_i+1}",
                "box": [x0, y0, x1, y1],
                "px_x": int(round(cx)),
                "px_y": int(round(cy)),
                "longitude": round(lon, 7) if lon is not None else None,
                "latitude": round(lat, 7) if lat is not None else None,
                "valid_ratio_pct": round(v_ratio * 100.0, 1),
                "relative_signal": float(np.mean(sub_ndvi)),
                "ndvi_std": float(np.std(sub_ndvi)),
            })
            unit_idx += 1

    if not units:
        raise ValueError("Không có ô lưới nào đạt tỷ lệ pixel hợp lệ tối thiểu.")

    unit_means = np.array([u["relative_signal"] for u in units], dtype=np.float64)
    # Dùng Median & Robust Std (1.4826 * MAD) để tránh các bảng GCP hoặc rìa đất làm lệch mặt bằng chuẩn
    ref_median = float(np.median(unit_means))
    mad = float(np.median(np.abs(unit_means - ref_median)))
    robust_std = max(1.4826 * mad, float(np.std(unit_means)) * 0.5, 1e-4)

    alerts: List[Dict[str, Any]] = []
    non_alerts: List[Dict[str, Any]] = []
    for u in units:
        z = (u["relative_signal"] - ref_median) / robust_std
        u["z_score"] = round(float(z), 2)
        u["relative_signal"] = round(float(u["relative_signal"]), 4)
        u["ndvi_std"] = round(float(u["ndvi_std"]), 4)
        if z <= z_threshold_medium:
            u["priority"] = "HIGH" if z <= z_threshold_high else "MEDIUM"
            u["system_alert"] = "CO"
            alerts.append(u)
        else:
            u["priority"] = "NORMAL"
            u["system_alert"] = "KHONG"
            non_alerts.append(u)

    # Sắp xếp cảnh báo theo mức độ ưu tiên (z_score thấp nhất lên đầu)
    alerts.sort(key=lambda x: x["z_score"])
    for i, a in enumerate(alerts, start=1):
        a["alert_id"] = f"A{i:03d}"
        a["status"] = "PENDING"

    # Chọn ngẫu nhiên mẫu KHÔNG cảnh báo để đi kiểm chứng thực địa (ước lượng FN - bỏ sót)
    rng = random.Random(random_seed)
    n_sample = min(non_alert_sample_size, len(non_alerts))
    sampled_non_alerts = rng.sample(non_alerts, n_sample) if n_sample > 0 else []
    sampled_non_alerts.sort(key=lambda x: x["unit_id"])
    for i, b in enumerate(sampled_non_alerts, start=1):
        b["alert_id"] = f"B{i:03d}"
        b["status"] = "PENDING"

    # 1. Xuất danh sách cảnh báo chuẩn CSV (đúng cột yêu cầu Kế hoạch khắc phục mục VII.2)
    alerts_csv = out_dir / "screening_alerts.csv"
    alert_fields = [
        "alert_id", "unit_id", "grid_cell", "longitude", "latitude",
        "px_x", "px_y", "relative_signal", "z_score", "priority", "status",
    ]
    with open(alerts_csv, "w", encoding="utf-8-sig", newline="") as f:
        w_csv = csv.DictWriter(f, fieldnames=alert_fields, extrasaction="ignore")
        w_csv.writeheader()
        w_csv.writerows(alerts)

    # 2. Xuất danh sách mẫu KHÔNG cảnh báo
    non_alerts_csv = out_dir / "non_alert_sample.csv"
    with open(non_alerts_csv, "w", encoding="utf-8-sig", newline="") as f:
        w_csv = csv.DictWriter(f, fieldnames=alert_fields, extrasaction="ignore")
        w_csv.writeheader()
        w_csv.writerows(sampled_non_alerts)

    # 3. Sinh mẫu nhật ký kiểm chứng thực địa (chỉ tạo nếu chưa có hoặc được yêu cầu ghi đè — KHÔNG bao giờ ghi đè kết quả thực địa đã nhập!)
    if overwrite_field_template or not field_csv_path.exists():
        field_csv_path.parent.mkdir(parents=True, exist_ok=True)
        fv_fields = [
            "check_id", "unit_id", "grid_cell", "longitude", "latitude",
            "relative_signal", "z_score", "system_alert", "priority",
            "actual_status", "cause", "split", "field_note",
        ]
        fv_rows = []
        for item in alerts + sampled_non_alerts:
            fv_rows.append({
                "check_id": item["alert_id"],
                "unit_id": item["unit_id"],
                "grid_cell": item["grid_cell"],
                "longitude": item["longitude"],
                "latitude": item["latitude"],
                "relative_signal": item["relative_signal"],
                "z_score": item["z_score"],
                "system_alert": item["system_alert"],
                "priority": item["priority"],
                "actual_status": "PENDING",
                "cause": "",
                "split": "eval",
                "field_note": "Điền CO_VAN_DE hoặc BINH_THUONG sau khi kiểm tra thực địa",
            })
        with open(field_csv_path, "w", encoding="utf-8-sig", newline="") as f:
            w_csv = csv.DictWriter(f, fieldnames=fv_fields)
            w_csv.writeheader()
            w_csv.writerows(fv_rows)

    # 4. Vẽ bản đồ phát hiện bất thường (NDVI + khung đỏ HIGH, cam MEDIUM, xanh dương mẫu đối chứng B)
    map_png = out_dir / "anomaly_map.png"
    fig, ax = plt.subplots(figsize=(10.5, 8.2), dpi=180)
    im = ax.imshow(ndvi, cmap="RdYlGn", vmin=vmin, vmax=vmax)
    for a in alerts:
        x0, y0, x1, y1 = a["box"]
        col = "#D32F2F" if a["priority"] == "HIGH" else "#F57C00"
        rect = mpatches.Rectangle((x0, y0), x1 - x0, y1 - y0, linewidth=2.0, edgecolor=col, facecolor="none")
        ax.add_patch(rect)
        ax.text(x0 + 6, y0 + 22, f"{a['alert_id']}\n({a['z_score']:+.1f}σ)", color="white", fontsize=7.5,
                fontweight="bold", bbox=dict(facecolor=col, alpha=0.82, pad=1.5, edgecolor="none"))
    for b in sampled_non_alerts:
        x0, y0, x1, y1 = b["box"]
        rect = mpatches.Rectangle((x0, y0), x1 - x0, y1 - y0, linewidth=1.6, edgecolor="#1565C0",
                                  linestyle="--", facecolor="none")
        ax.add_patch(rect)
        ax.text(x0 + 6, y0 + 20, b["alert_id"], color="white", fontsize=7.5, fontweight="bold",
                bbox=dict(facecolor="#1565C0", alpha=0.82, pad=1.5, edgecolor="none"))

    ax.set_title(
        f"LAB 6 — BẢN ĐỒ SÀNG LỌC BẤT THƯỜNG TƯƠNG ĐỐI ({len(alerts)}/{len(units)} ô cảnh báo | Không chẩn đoán)",
        fontsize=11, fontweight="bold",
    )
    ax.axis("off")
    cbar = fig.colorbar(im, ax=ax, fraction=0.042, pad=0.02)
    cbar.set_label("NDVI tương đối (relative_signal)", fontsize=9.5)
    legend_handles = [
        mpatches.Patch(edgecolor="#D32F2F", facecolor="none", linewidth=2, label=f"Cảnh báo HIGH (z ≤ {z_threshold_high})"),
        mpatches.Patch(edgecolor="#F57C00", facecolor="none", linewidth=2, label=f"Cảnh báo MEDIUM ({z_threshold_high} < z ≤ {z_threshold_medium})"),
        mpatches.Patch(edgecolor="#1565C0", facecolor="none", linewidth=1.6, linestyle="--", label="Mẫu KHÔNG cảnh báo (kiểm chứng FN)"),
    ]
    ax.legend(handles=legend_handles, loc="lower left", fontsize=8.5, framealpha=0.9)
    fig.tight_layout()
    fig.savefig(map_png, bbox_inches="tight")
    plt.close(fig)

    workload_saved_pct = round((1.0 - len(alerts) / len(units)) * 100.0, 1) if units else 0.0
    summary = {
        "source_orthomosaic": str(ortho_path),
        "crs": geo_meta.get("crs_text") or "UNKNOWN",
        "reference_type": "tu-che",
        "signal_type": "relative_signal",
        "disclaimer": "AgriScan là hệ thống sàng lọc dựa trên tín hiệu tương đối, KHÔNG phải hệ thống chẩn đoán bệnh cây.",
        "grid": f"{grid_rows}x{grid_cols}",
        "total_valid_units": len(units),
        "alert_count": len(alerts),
        "high_priority_count": sum(1 for a in alerts if a["priority"] == "HIGH"),
        "medium_priority_count": sum(1 for a in alerts if a["priority"] == "MEDIUM"),
        "non_alert_sample_count": len(sampled_non_alerts),
        "ref_median_ndvi": round(ref_median, 4),
        "robust_std_ndvi": round(robust_std, 4),
        "z_threshold_medium": z_threshold_medium,
        "z_threshold_high": z_threshold_high,
        "estimated_workload_reduction_pct": workload_saved_pct,
        "workload_statement": f"Thay vì kiểm tra toàn bộ {len(units)} vùng cây, hệ thống sàng lọc chỉ cần ưu tiên kiểm tra {len(alerts)} vùng cảnh báo (giảm {workload_saved_pct:.1f}% công kiểm tra).",
        "alerts_csv": str(alerts_csv),
        "non_alert_sample_csv": str(non_alerts_csv),
        "anomaly_map_png": str(map_png),
        "field_verification_csv": str(field_csv_path),
    }
    with open(out_dir / "detection_summary.json", "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    return summary
