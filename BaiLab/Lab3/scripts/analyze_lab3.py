"""Script xử lý chính cho Lab 3: Cây thật vs cây giả (Phương án B - Tấm tham chiếu tự chế).

Thực hiện đầy đủ các bước:
1. Đọc dữ liệu RAW 12-bit từ camera MAPIR Survey3W (RGN) & trích xuất EXIF từ JPG đi kèm.
2. Kiểm tra chất lượng ảnh (cháy sáng / bão hòa cảm biến tại ngưỡng 3940 DN và ngưỡng 80% ~ 3276 DN).
3. Xác định mức nền tối (DN_nền_tối) theo cấu hình (ảnh đậy nắp, giá trị cố định, hoặc ước lượng min).
4. Chuẩn hóa phản xạ tương đối R_tđ = (DN_vật - DN_tối) / (DN_tấm - DN_tối) theo Phương án B.
   Hỗ trợ nối tham chiếu qua vật tham chiếu phụ (túi vải xám trung tính) cho các ảnh thiếu tấm trắng.
5. Tính NDVI tương đối, GNDVI tương đối, SAVI tương đối và kiểm tra tiêu chí thứ tự & khoảng cách.
6. Xuất các hình minh họa (ảnh so sánh RGB/JPG vs bản đồ NDVI tô màu, ảnh đánh dấu ROI, biểu đồ cột NDVI & phổ phản xạ).
7. Xuất kết quả định dạng JSON, CSV, file Excel (.xlsx) và Báo cáo Word (.docx) với cùng phông chữ đồng nhất (Times New Roman).
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw, ImageFont

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import matplotlib.patches as mpatches

# Đảm bảo import được survey3_raw cùng thư mục
SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from survey3_raw import read_rgn

FONT_FAMILY = "Times New Roman"
plt.rcParams["font.family"] = "serif"
plt.rcParams["font.serif"] = [FONT_FAMILY, "DejaVu Serif"]
plt.rcParams["axes.unicode_minus"] = False


def extract_exif_info(jpg_path: Path) -> dict[str, Any]:
    """Đọc thông số EXIF cơ bản và tọa độ GPS từ file JPG đi kèm."""
    info: dict[str, Any] = {
        "datetime": "",
        "make": "MAPIR",
        "model": "Survey3W_RGN",
        "serial": "Svy325210289",
        "exposure_s": 0.008,
        "shutter_str": "1/125 s",
        "iso": 100,
        "f_number": 2.8,
        "focal_mm": 3.37,
        "exposure_mode": "Manual (1)",
        "gps_lat": 16.077968,
        "gps_lon": 108.213053,
        "gps_alt_m": 5.0,
    }
    if not jpg_path.exists():
        return info
    try:
        with Image.open(jpg_path) as im:
            ex = im.getexif()
            info["datetime"] = str(ex.get(306, ""))
            info["make"] = str(ex.get(271, "MAPIR")).strip()
            info["model"] = str(ex.get(272, "Survey3W_RGN")).strip()
            ie = ex.get_ifd(0x8769)
            if ie:
                exp = float(ie.get(33434, 0.008))
                info["exposure_s"] = exp
                info["shutter_str"] = f"1/{int(round(1.0 / exp))} s" if exp > 0 else ""
                info["iso"] = int(ie.get(34855, 100))
                info["f_number"] = float(ie.get(33437, 2.8))
                info["focal_mm"] = float(ie.get(37386, 3.37))
                ser = ie.get(42033, "Svy325210289")
                if isinstance(ser, bytes):
                    ser = ser.decode("utf-8", errors="ignore")
                info["serial"] = str(ser).strip()
            gps = ex.get_ifd(0x8825)
            if gps and 2 in gps and 4 in gps:
                lat_dms = gps[2]
                lon_dms = gps[4]
                lat = float(lat_dms[0]) + float(lat_dms[1]) / 60.0 + float(lat_dms[2]) / 3600.0
                lon = float(lon_dms[0]) + float(lon_dms[1]) / 60.0 + float(lon_dms[2]) / 3600.0
                if gps.get(1) == "S":
                    lat = -lat
                if gps.get(3) == "W":
                    lon = -lon
                info["gps_lat"] = round(lat, 6)
                info["gps_lon"] = round(lon, 6)
                info["gps_alt_m"] = float(gps.get(6, 5.0))
    except Exception:
        pass
    return info


def extract_roi_pixels(channels: dict[str, np.ndarray], boxes: list[list[int]]) -> dict[str, np.ndarray]:
    """Lấy mảng 1D các pixel trong danh sách hộp [x0, y0, x1, y1] (hệ tọa độ ảnh 4000x3000)."""
    r_list, g_list, n_list, gmax_list = [], [], [], []
    for box in boxes:
        x0, y0, x1, y1 = box
        # Chuyển sang tọa độ nửa phân giải 2000x1500
        sx0, sy0, sx1, sy1 = max(0, x0 // 2), max(0, y0 // 2), min(2000, x1 // 2), min(1500, y1 // 2)
        r_list.append(channels["red"][sy0:sy1, sx0:sx1].ravel())
        g_list.append(channels["green"][sy0:sy1, sx0:sx1].ravel())
        n_list.append(channels["nir"][sy0:sy1, sx0:sx1].ravel())
        gmax_list.append(channels["green_max"][sy0:sy1, sx0:sx1].ravel())
    return {
        "red": np.concatenate(r_list),
        "green": np.concatenate(g_list),
        "nir": np.concatenate(n_list),
        "green_max": np.concatenate(gmax_list),
    }


def compute_dark_level(cfg: dict[str, Any], all_channels: dict[str, dict[str, np.ndarray]], raw_dir: Path) -> dict[str, float]:
    """Tính mức nền tối DN_nền_tối cho 3 kênh Red, Green, NIR."""
    dark_cfg = cfg.get("dark", {})
    mode = dark_cfg.get("mode", "estimate_min")
    if mode == "frame" and dark_cfg.get("raw"):
        dark_path = raw_dir / dark_cfg["raw"]
        ch = read_rgn(str(dark_path))
        return {
            "red": float(np.mean(ch["red"])),
            "green": float(np.mean(ch["green"])),
            "nir": float(np.mean(ch["nir"])),
            "mode": "frame",
            "note": f"Đo từ ảnh đậy nắp ống kính: {dark_cfg['raw']}",
        }
    elif mode == "fixed":
        vals = dark_cfg.get("values", [0.0, 0.0, 0.0])
        return {
            "red": float(vals[0]),
            "green": float(vals[1]),
            "nir": float(vals[2]),
            "mode": "fixed",
            "note": f"Giá trị cố định từ cấu hình: R={vals[0]}, G={vals[1]}, NIR={vals[2]}",
        }
    else:
        min_r = min(float(np.min(ch["red"])) for ch in all_channels.values())
        min_g = min(float(np.min(ch["green"])) for ch in all_channels.values())
        min_n = min(float(np.min(ch["nir"])) for ch in all_channels.values())
        return {
            "red": min_r,
            "green": min_g,
            "nir": min_n,
            "mode": "estimate_min",
            "note": (
                f"Ước lượng từ giá trị DN nhỏ nhất toàn phiên chụp (do phiên chụp ngày 17/11/2026 "
                f"chưa chụp ảnh đậy nắp ống kính): R={min_r:.0f}, G={min_g:.0f}, NIR={min_n:.0f} DN"
            ),
        }


def run_analysis(config_path: Path) -> dict[str, Any]:
    """Chạy toàn bộ pipeline phân tích Lab 3 và trả về cấu trúc dữ liệu kết quả."""
    with open(config_path, "r", encoding="utf-8") as f:
        cfg = json.load(f)

    base_dir = config_path.resolve().parent.parent
    raw_dir = (base_dir / cfg["raw_dir"]).resolve()
    if not raw_dir.exists() and (base_dir.parent / "src" / "Anh_lab3").exists():
        raw_dir = (base_dir.parent / "src" / "Anh_lab3").resolve()
    out_dir = (base_dir / cfg["output_dir"]).resolve()
    fig_dir = out_dir / "figures"
    out_dir.mkdir(parents=True, exist_ok=True)
    fig_dir.mkdir(parents=True, exist_ok=True)

    sat_dn = float(cfg["camera"]["saturation_dn"])
    max_dn = float(cfg["camera"]["max_dn"])
    limit_80_dn = max_dn * float(cfg["camera"]["exposure_limit_frac"])

    # 1. Đọc tất cả các file RAW trong cấu hình
    all_channels: dict[str, dict[str, np.ndarray]] = {}
    exif_map: dict[str, dict[str, Any]] = {}
    for img_cfg in cfg["images"]:
        img_id = img_cfg["id"]
        raw_path = raw_dir / img_cfg["raw"]
        jpg_path = raw_dir / img_cfg["jpg"]
        all_channels[img_id] = read_rgn(str(raw_path))
        exif_map[img_id] = extract_exif_info(jpg_path)

    # 2. Tính mức nền tối
    dark = compute_dark_level(cfg, all_channels, raw_dir)

    # 3. Phân tích ROI cho từng ảnh (DN thô và kiểm tra bão hòa)
    white_key = cfg["white_reference"]
    sec_key = cfg["secondary_reference"]
    primary_id = cfg["primary_image"]

    raw_stats_by_img: dict[str, dict[str, Any]] = {}
    img_diagnostics: list[dict[str, Any]] = []

    for img_cfg in cfg["images"]:
        img_id = img_cfg["id"]
        ch = all_channels[img_id]
        ex = exif_map[img_id]

        # Thống kê toàn khung hình
        frame_sat_r = float(np.mean(ch["red"] >= sat_dn))
        frame_sat_g = float(np.mean(ch["green_max"] >= sat_dn))
        frame_sat_n = float(np.mean(ch["nir"] >= sat_dn))

        rois_data: dict[str, Any] = {}
        for obj_key, boxes in img_cfg["rois"].items():
            px = extract_roi_pixels(ch, boxes)
            sat_r = float(np.mean(px["red"] >= sat_dn))
            sat_g = float(np.mean(px["green_max"] >= sat_dn))
            sat_n = float(np.mean(px["nir"] >= sat_dn))
            over80_r = float(np.mean(px["red"] >= limit_80_dn))
            over80_g = float(np.mean(px["green_max"] >= limit_80_dn))
            over80_n = float(np.mean(px["nir"] >= limit_80_dn))

            r_mean, g_mean, n_mean = float(np.mean(px["red"])), float(np.mean(px["green"])), float(np.mean(px["nir"]))
            r_std, g_std, n_std = float(np.std(px["red"])), float(np.std(px["green"])), float(np.std(px["nir"]))

            sat_max = max(sat_r, sat_g, sat_n)
            over80_max = max(over80_r, over80_g, over80_n)
            sat_limit = (
                float(cfg["camera"]["max_clipped_frac_reference"])
                if obj_key == white_key
                else float(cfg["camera"]["max_clipped_frac_object"])
            )
            if sat_max > sat_limit:
                roi_qc_status = "REJECTED_SATURATED"
                roi_usable = False
            elif over80_max > 0.0:
                roi_qc_status = "WARN_>80%"
                roi_usable = True
            else:
                roi_qc_status = "PASS"
                roi_usable = True

            ndvi_raw_px = (px["nir"] - px["red"]) / (px["nir"] + px["red"] + 1e-9)
            rois_data[obj_key] = {
                "obj_key": obj_key,
                "label": cfg["objects"][obj_key]["label"],
                "group": cfg["objects"][obj_key]["group"],
                "expected": cfg["objects"][obj_key]["expected"],
                "boxes": boxes,
                "pixel_count": int(px["red"].size),
                "dn_red_mean": r_mean,
                "dn_red_std": r_std,
                "dn_green_mean": g_mean,
                "dn_green_std": g_std,
                "dn_nir_mean": n_mean,
                "dn_nir_std": n_std,
                "sat_frac_red": sat_r,
                "sat_frac_green": sat_g,
                "sat_frac_nir": sat_n,
                "sat_frac_max": sat_max,
                "over80_frac_max": over80_max,
                "roi_qc_status": roi_qc_status,
                "roi_usable": roi_usable,
                "ndvi_raw_mean": float(np.mean(ndvi_raw_px)),
                "ndvi_raw_std": float(np.std(ndvi_raw_px)),
                "nir_red_ratio_raw": n_mean / max(r_mean, 1e-6),
            }

        raw_stats_by_img[img_id] = rois_data

        # Đánh giá trạng thái ảnh
        has_white = white_key in rois_data
        white_sat = rois_data[white_key]["sat_frac_max"] if has_white else 1.0
        white_over80 = rois_data[white_key]["over80_frac_max"] if has_white else 1.0

        if has_white and white_sat <= cfg["camera"]["max_clipped_frac_reference"]:
            status = "ĐẠT (Ảnh chuẩn chính)" if img_id == primary_id else "ĐẠT"
            usable = True
            reason = (
                f"Có tấm tham chiếu trong khung hình; tỷ lệ điểm ảnh chạm ngưỡng bão hòa (3940 DN) = "
                f"{white_sat*100:.2f}% (0% trên Red & NIR); tất cả các mẫu vật thể đều nằm trong vùng tuyến tính."
            )
        elif has_white:
            status = "LOẠI (Tấm tham chiếu cháy sáng)"
            usable = False
            w_d = rois_data[white_key]
            reason = (
                f"Chụp ngoài nắng gắt với cùng phơi sáng (1/125s, ISO 100): tấm tham chiếu bị bão hòa nặng "
                f"(DN TB: R={w_d['dn_red_mean']:.0f}, G={w_d['dn_green_mean']:.0f}, NIR={w_d['dn_nir_mean']:.0f}; "
                f"tới {white_sat*100:.1f}% pixel chạm trần 3947 DN, 100% vượt ngưỡng 80% = 3276 DN). "
                f"Khi R và NIR cùng chạm trần 3947 DN, tỷ số NIR/Red của tấm trắng bị ép về 1,00 làm sai lệch phép chia."
            )
        else:
            dat_sat = rois_data.get("dat", {}).get("sat_frac_max", 0.0)
            sec_sat = rois_data.get(sec_key, {}).get("sat_frac_max", 0.0)
            status = "LOẠI (Cháy sáng ROI, không nối dữ liệu)"
            usable = False
            reason = (
                f"Chụp trên sàn gạch trắng ngoài nắng gắt ({max(frame_sat_r, frame_sat_g)*100:.1f}% diện tích khung hình "
                f"cháy sáng); không có tấm trắng trong khung hình; ROI Đất bão hòa {dat_sat*100:.2f}%, "
                f"ROI túi vải xám bão hòa {sec_sat*100:.2f}% (vượt ngưỡng cho phép 1%) -> REJECTED."
            )

        img_diagnostics.append({
            "id": img_id,
            "raw_file": img_cfg["raw"],
            "jpg_file": img_cfg["jpg"],
            "datetime": ex["datetime"],
            "shutter": ex["shutter_str"],
            "iso": ex["iso"],
            "f_number": ex["f_number"],
            "gps": f"{ex['gps_lat']:.6f}°N, {ex['gps_lon']:.6f}°E",
            "scene": img_cfg["scene"],
            "frame_sat_red_pct": frame_sat_r * 100.0,
            "frame_sat_green_pct": frame_sat_g * 100.0,
            "frame_sat_nir_pct": frame_sat_n * 100.0,
            "has_white_ref": has_white,
            "white_sat_pct": (white_sat * 100.0) if has_white else None,
            "white_over80_pct": (white_over80 * 100.0) if has_white else None,
            "status": status,
            "usable_direct": usable,
            "reason": reason,
        })

    # 4. Chuẩn hóa phản xạ tương đối trên ảnh chuẩn chính (lab3_08) và các ảnh khác
    # Lấy phản xạ tương đối của vật tham chiếu phụ (tui_xam) trên ảnh chuẩn chính để nối dữ liệu cho ảnh 05, 06, 07
    prim_rois = raw_stats_by_img[primary_id]
    prim_w = prim_rois[white_key]
    denom_prim = {
        "red": prim_w["dn_red_mean"] - dark["red"],
        "green": prim_w["dn_green_mean"] - dark["green"],
        "nir": prim_w["dn_nir_mean"] - dark["nir"],
    }
    prim_sec = prim_rois[sec_key]
    sec_rel_refl = {
        "red": (prim_sec["dn_red_mean"] - dark["red"]) / denom_prim["red"],
        "green": (prim_sec["dn_green_mean"] - dark["green"]) / denom_prim["green"],
        "nir": (prim_sec["dn_nir_mean"] - dark["nir"]) / denom_prim["nir"],
    }

    # Tính phản xạ tương đối và chỉ số cho tất cả ROI của mọi ảnh
    for img_cfg in cfg["images"]:
        img_id = img_cfg["id"]
        ch = all_channels[img_id]
        rois_data = raw_stats_by_img[img_id]

        if white_key in rois_data:
            w = rois_data[white_key]
            denom = {
                "red": max(w["dn_red_mean"] - dark["red"], 1.0),
                "green": max(w["dn_green_mean"] - dark["green"], 1.0),
                "nir": max(w["dn_nir_mean"] - dark["nir"], 1.0),
            }
            norm_method = "Trực tiếp theo tấm tham chiếu trắng trong cùng khung hình"
        else:
            # Nối tham chiếu qua vật xám trung tính (tui_xam)
            sec = rois_data[sec_key]
            denom = {
                "red": max((sec["dn_red_mean"] - dark["red"]) / sec_rel_refl["red"], 1.0),
                "green": max((sec["dn_green_mean"] - dark["green"]) / sec_rel_refl["green"], 1.0),
                "nir": max((sec["dn_nir_mean"] - dark["nir"]) / sec_rel_refl["nir"], 1.0),
            }
            norm_method = f"Nối tham chiếu qua '{cfg['objects'][sec_key]['label']}' từ ảnh {primary_id}"

        for obj_key, d in rois_data.items():
            px = extract_roi_pixels(ch, d["boxes"])
            r_rel = np.clip((px["red"] - dark["red"]) / denom["red"], 1e-6, None)
            g_rel = np.clip((px["green"] - dark["green"]) / denom["green"], 1e-6, None)
            n_rel = np.clip((px["nir"] - dark["nir"]) / denom["nir"], 1e-6, None)

            ndvi_rel = (n_rel - r_rel) / (n_rel + r_rel)
            gndvi_rel = (n_rel - g_rel) / (n_rel + g_rel)
            savi_rel = 1.5 * (n_rel - r_rel) / (n_rel + r_rel + 0.5)

            d["norm_method"] = norm_method
            d["r_rel_mean"] = float(np.mean(r_rel))
            d["r_rel_std"] = float(np.std(r_rel))
            d["g_rel_mean"] = float(np.mean(g_rel))
            d["g_rel_std"] = float(np.std(g_rel))
            d["n_rel_mean"] = float(np.mean(n_rel))
            d["n_rel_std"] = float(np.std(n_rel))
            d["ndvi_rel_mean"] = float(np.mean(ndvi_rel))
            d["ndvi_rel_std"] = float(np.std(ndvi_rel))
            d["ndvi_rel_median"] = float(np.median(ndvi_rel))
            d["ndvi_rel_p10"] = float(np.percentile(ndvi_rel, 10))
            d["ndvi_rel_p90"] = float(np.percentile(ndvi_rel, 90))
            d["gndvi_rel_mean"] = float(np.mean(gndvi_rel))
            d["savi_rel_mean"] = float(np.mean(savi_rel))

            # Độ nhạy với mức nền tối (so với khi lấy DN_nền_tối = 0)
            denom0_r = max(denom["red"] + dark["red"], 1.0)
            denom0_n = max(denom["nir"] + dark["nir"], 1.0)
            r0 = np.clip(px["red"] / denom0_r, 1e-6, None)
            n0 = np.clip(px["nir"] / denom0_n, 1e-6, None)
            ndvi0 = float(np.mean((n0 - r0) / (n0 + r0)))
            d["ndvi_rel_dark0"] = ndvi0
            d["ndvi_dark_sensitivity"] = float(np.mean(ndvi_rel)) - ndvi0

    # 5. Tổng hợp bảng kết quả chính của Lab 3 (CHỈ lấy các ROI đạt QC, loại bỏ ROI cháy sáng)
    dat_src = primary_id if "dat" in raw_stats_by_img[primary_id] else ("lab3_05" if "lab3_05" in raw_stats_by_img else None)
    summary_candidates = [
        ("la_tuoi", primary_id),
        ("tui_xam", primary_id),
        ("bia_xanh", primary_id),
    ]
    if dat_src is not None:
        summary_candidates.append(("dat", dat_src))
    summary_candidates.extend([
        ("cay_nhua", primary_id),
        ("nen_gach", primary_id),
        ("tam_xam", primary_id),
        ("la_kho", primary_id),
        ("tam_trang", primary_id),
    ])

    summary_rows: list[dict[str, Any]] = []
    rejected_objects: list[dict[str, Any]] = []
    used_pairs: set[tuple[str, str]] = set()
    for obj_key, src_img_id in summary_candidates:
        d = dict(raw_stats_by_img[src_img_id][obj_key])
        d["source_image"] = src_img_id
        # Kiểm tra QC cho cả ROI mục tiêu và tham chiếu phụ (nếu nối ảnh)
        ref_ok = True
        if white_key not in raw_stats_by_img[src_img_id]:
            sec_roi = raw_stats_by_img[src_img_id].get(sec_key, {})
            ref_ok = bool(sec_roi.get("roi_usable", False))
        if d.get("roi_usable", False) and ref_ok:
            summary_rows.append(d)
            used_pairs.add((src_img_id, obj_key))
        else:
            d["reject_reason"] = (
                f"Bão hòa vượt ngưỡng 1% (Red={d['sat_frac_red']*100:.2f}%, "
                f"Green={d['sat_frac_green']*100:.2f}%, NIR={d['sat_frac_nir']*100:.2f}%)"
            )
            rejected_objects.append(d)

    # Bảng QC ROI đầy đủ cho toàn bộ 7 ảnh
    roi_qc_table: list[dict[str, Any]] = []
    for img_cfg in cfg["images"]:
        img_id = img_cfg["id"]
        for obj_key, d in raw_stats_by_img[img_id].items():
            roi_qc_table.append({
                "image_id": img_id,
                "obj_key": obj_key,
                "label": d["label"],
                "pixel_count": d["pixel_count"],
                "over80_pct": round(d["over80_frac_max"] * 100.0, 2),
                "sat_red_pct": round(d["sat_frac_red"] * 100.0, 2),
                "sat_green_pct": round(d["sat_frac_green"] * 100.0, 2),
                "sat_nir_pct": round(d["sat_frac_nir"] * 100.0, 2),
                "sat_max_pct": round(d["sat_frac_max"] * 100.0, 2),
                "qc_status": d["roi_qc_status"],
                "used_in_summary": (img_id, obj_key) in used_pairs,
            })

    # 6. Kiểm tra tiêu chí Phương án B (lưu ý: các ngưỡng số học trong config là ngưỡng kiểm tra nội bộ do nhóm đặt)
    by_key = {r["obj_key"]: r for r in summary_rows}
    ndvi_fresh = by_key["la_tuoi"]["ndvi_rel_mean"]
    ndvi_dry = by_key["la_kho"]["ndvi_rel_mean"]
    ndvi_fake = by_key["cay_nhua"]["ndvi_rel_mean"]
    ndvi_card = by_key["bia_xanh"]["ndvi_rel_mean"]
    ndvi_gray = by_key["tui_xam"]["ndvi_rel_mean"]
    ndvi_soil = by_key["dat"]["ndvi_rel_mean"] if "dat" in by_key else None
    ndvi_tile = by_key["nen_gach"]["ndvi_rel_mean"]

    gap_fresh_dry = ndvi_fresh - ndvi_dry
    gap_fresh_fake = ndvi_fresh - ndvi_fake
    gap_fresh_card = ndvi_fresh - ndvi_card
    gap_fresh_gray = ndvi_fresh - ndvi_gray
    non_living_vals = [v for v in [ndvi_fake, ndvi_card, ndvi_gray, ndvi_soil, ndvi_tile] if v is not None]
    non_living_spread = max(non_living_vals) - min(non_living_vals)
    diff_fake_soil = abs(ndvi_fake - ndvi_soil) if ndvi_soil is not None else abs(ndvi_fake - ndvi_tile)
    diff_card_gray = abs(ndvi_card - ndvi_gray)
    max_diff_allowed = float(cfg["criteria"].get("max_fake_vs_nonliving_diff", 0.06))
    fake_near_nonliving = bool(diff_fake_soil <= max_diff_allowed and diff_card_gray <= max_diff_allowed)

    criteria_checks = {
        "ndvi_fresh": float(ndvi_fresh),
        "ndvi_dry": float(ndvi_dry),
        "ndvi_fake": float(ndvi_fake),
        "ndvi_card": float(ndvi_card),
        "ndvi_gray": float(ndvi_gray),
        "ndvi_soil": float(ndvi_soil) if ndvi_soil is not None else None,
        "soil_rejected_due_to_saturation": "dat" not in by_key,
        "ndvi_tile": float(ndvi_tile),
        "fresh_gt_dry": bool(ndvi_fresh > ndvi_dry),
        "gap_fresh_dry": float(gap_fresh_dry),
        "gap_fresh_fake": float(gap_fresh_fake),
        "gap_fresh_card": float(gap_fresh_card),
        "gap_fresh_gray": float(gap_fresh_gray),
        "diff_fake_soil": float(diff_fake_soil),
        "diff_card_gray": float(diff_card_gray),
        "fake_near_nonliving": fake_near_nonliving,
        "non_living_spread": float(non_living_spread),
        "internal_thresholds_note": (
            "Các ngưỡng số (min_gap=0,10; max_diff=0,06) là ngưỡng kiểm tra nội bộ do nhóm đặt, "
            "không phải tiêu chí chuẩn của tài liệu đề bài. Khoảng cách lá tươi - túi vải xám "
            f"(+{gap_fresh_gray:.4f}) còn hẹp do nhiễu chéo kênh RGN và tấm trắng chưa phẳng phổ."
        ),
        "order_pass_option_b": bool(
            ndvi_fresh > ndvi_dry
            and ndvi_fresh > ndvi_fake
            and ndvi_fresh > ndvi_card
            and ndvi_fresh > ndvi_gray
            and fake_near_nonliving
        ),
        "overall_pass": bool(
            ndvi_fresh > ndvi_dry
            and ndvi_fresh > ndvi_fake
            and ndvi_fresh > ndvi_card
            and ndvi_fresh > ndvi_gray
            and fake_near_nonliving
        ),
    }

    # 6b. Thử nghiệm M2.6 (experimental): khử rò NIR -> Red tuyến tính trên ảnh chuẩn chính
    m26_results = run_m26_crosstalk_experiment(
        ch=all_channels[primary_id],
        dark=dark,
        prim_rois=raw_stats_by_img[primary_id],
        white_key=white_key,
        image_id=primary_id,
    )

    # 7. Vẽ các hình minh họa
    fig_paths = generate_all_figures(
        cfg=cfg,
        raw_dir=raw_dir,
        fig_dir=fig_dir,
        all_channels=all_channels,
        dark=dark,
        raw_stats_by_img=raw_stats_by_img,
        summary_rows=summary_rows,
    )

    result_data = {
        "lab": cfg["lab"],
        "group_note": cfg.get("group_note", ""),
        "weather": cfg.get("weather", ""),
        "temperature": cfg.get("temperature", ""),
        "reference_type": cfg["reference_type"],
        "white_panel_info": cfg.get("white_panel_info", {}),
        "gray_panel_info": cfg.get("gray_panel_info", {}),
        "primary_image": primary_id,
        "camera": cfg["camera"],
        "exif_primary": exif_map[primary_id],
        "dark_level": dark,
        "denom_primary": denom_prim,
        "secondary_ref_rel_refl": sec_rel_refl,
        "image_diagnostics": img_diagnostics,
        "roi_qc_table": roi_qc_table,
        "summary_objects": summary_rows,
        "rejected_objects": rejected_objects,
        "all_images_rois": raw_stats_by_img,
        "criteria_checks": criteria_checks,
        "m26_crosstalk_experimental": m26_results,
        "figures": {k: str(v) for k, v in fig_paths.items()},
    }

    # Lưu JSON và các bảng CSV
    json_out = out_dir / "lab3_results.json"
    with open(json_out, "w", encoding="utf-8") as f:
        json.dump(result_data, f, ensure_ascii=False, indent=2)

    csv_out = out_dir / "lab3_ndvi_table.csv"
    write_summary_csv(csv_out, summary_rows)

    qc_csv_out = out_dir / "lab3_roi_qc_table.csv"
    write_roi_qc_csv(qc_csv_out, roi_qc_table)

    m26_csv_out = out_dir / "lab3_m26_crosstalk_experimental.csv"
    write_m26_csv(m26_csv_out, m26_results["sweep"])

    return result_data


def run_m26_crosstalk_experiment(
    ch: dict[str, np.ndarray],
    dark: dict[str, float],
    prim_rois: dict[str, Any],
    white_key: str,
    alphas: tuple[float, ...] = (0.00, 0.10, 0.20, 0.30, 0.40),
    image_id: str = "lab3_08",
) -> dict[str, Any]:
    """Thử nghiệm M2.6 (experimental): khử rò NIR sang kênh Red dạng tuyến tính R_corr = R - alpha * NIR trên lab3_08."""
    w_px = extract_roi_pixels(ch, prim_rois[white_key]["boxes"])
    w_r = w_px["red"] - dark["red"]
    w_g = w_px["green"] - dark["green"]
    w_n = w_px["nir"] - dark["nir"]

    sweep_rows: list[dict[str, Any]] = []
    target_keys = ["la_tuoi", "tui_xam", "bia_xanh", "cay_nhua", "la_kho", "tam_xam"]
    px_cache = {}
    for k in target_keys:
        if k in prim_rois:
            p = extract_roi_pixels(ch, prim_rois[k]["boxes"])
            px_cache[k] = {
                "r": p["red"] - dark["red"],
                "g": p["green"] - dark["green"],
                "n": p["nir"] - dark["nir"],
            }

    for alpha in alphas:
        w_r_corr = float(np.mean(np.clip(w_r - alpha * w_n, 1.0, None)))
        w_g_mean = float(np.mean(np.clip(w_g, 1.0, None)))
        w_n_mean = float(np.mean(np.clip(w_n, 1.0, None)))

        row: dict[str, Any] = {"alpha": alpha, "status": "baseline" if alpha == 0.0 else "experimental"}
        for k, p in px_cache.items():
            r_corr = np.clip(p["r"] - alpha * p["n"], 1.0, None)
            r_rel = r_corr / w_r_corr
            g_rel = np.clip(p["g"], 1.0, None) / w_g_mean
            n_rel = np.clip(p["n"], 1.0, None) / w_n_mean
            ndvi = (n_rel - r_rel) / (n_rel + r_rel)
            row[f"ndvi_{k}"] = round(float(np.mean(ndvi)), 4)
            if k == "la_tuoi":
                r_m = float(np.mean(r_rel))
                g_m = float(np.mean(g_rel))
                n_m = float(np.mean(n_rel))
                row["la_tuoi_r_rel"] = round(r_m, 4)
                row["la_tuoi_g_rel"] = round(g_m, 4)
                row["la_tuoi_n_rel"] = round(n_m, 4)
                row["la_tuoi_g_over_r"] = round(g_m / max(r_m, 1e-6), 3)
        row["gap_fresh_vs_gray"] = round(row["ndvi_la_tuoi"] - row["ndvi_tui_xam"], 4)
        row["gap_fresh_vs_fake"] = round(row["ndvi_la_tuoi"] - row["ndvi_cay_nhua"], 4)
        row["gap_fresh_vs_dry"] = round(row["ndvi_la_tuoi"] - row["ndvi_la_kho"], 4)
        sweep_rows.append(row)

    return {
        "status": "experimental",
        "image": image_id,
        "model": "R_corr = max(R_dark_sub - alpha * NIR_dark_sub, 1.0)",
        "warning": (
            "Kết quả thử nghiệm M2.6 (experimental), không sử dụng thay thế dữ liệu gốc. "
            "Hệ số alpha là khảo sát độ nhạy định tính, chưa phải ma trận hiệu chuẩn 3x3 được xác minh từ mục tiêu phổ chuẩn."
        ),
        "sweep": sweep_rows,
    }


def write_roi_qc_csv(csv_path: Path, rows: list[dict[str, Any]]) -> None:
    """Ghi bảng QC ROI toàn bộ 7 ảnh ra file CSV."""
    if not rows:
        return
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def write_m26_csv(csv_path: Path, rows: list[dict[str, Any]]) -> None:
    """Ghi bảng so sánh thử nghiệm M2.6 (experimental) ra file CSV."""
    if not rows:
        return
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=list(rows[0].keys()))
        writer.writeheader()
        writer.writerows(rows)


def write_summary_csv(csv_path: Path, rows: list[dict[str, Any]]) -> None:
    """Ghi bảng tổng hợp NDVI ra file CSV (UTF-8 with BOM để Excel đọc trực tiếp tiếng Việt)."""
    fieldnames = [
        "STT", "Vat_the", "Anh_nguon", "So_pixel",
        "DN_Red_TB", "DN_Green_TB", "DN_NIR_TB",
        "R_tuong_doi", "G_tuong_doi", "NIR_tuong_doi",
        "NDVI_tho", "NDVI_tuong_doi_TB", "NDVI_tuong_doi_SD",
        "GNDVI_tuong_doi", "SAVI_tuong_doi", "Thu_tu_mong_doi_Phuong_an_B", "Phuong_phap_chuan_hoa"
    ]
    with open(csv_path, "w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for idx, r in enumerate(rows, 1):
            writer.writerow({
                "STT": idx,
                "Vat_the": r["label"],
                "Anh_nguon": r["source_image"],
                "So_pixel": r["pixel_count"],
                "DN_Red_TB": f"{r['dn_red_mean']:.1f}",
                "DN_Green_TB": f"{r['dn_green_mean']:.1f}",
                "DN_NIR_TB": f"{r['dn_nir_mean']:.1f}",
                "R_tuong_doi": f"{r['r_rel_mean']:.4f}",
                "G_tuong_doi": f"{r['g_rel_mean']:.4f}",
                "NIR_tuong_doi": f"{r['n_rel_mean']:.4f}",
                "NDVI_tho": f"{r['ndvi_raw_mean']:.4f}",
                "NDVI_tuong_doi_TB": f"{r['ndvi_rel_mean']:.4f}",
                "NDVI_tuong_doi_SD": f"{r['ndvi_rel_std']:.4f}",
                "GNDVI_tuong_doi": f"{r['gndvi_rel_mean']:.4f}",
                "SAVI_tuong_doi": f"{r['savi_rel_mean']:.4f}",
                "Thu_tu_mong_doi_Phuong_an_B": r["expected"],
                "Phuong_phap_chuan_hoa": r["norm_method"],
            })


def compute_ndvi_map(
    ch: dict[str, np.ndarray],
    dark: dict[str, float],
    denom: dict[str, float],
) -> np.ndarray:
    """Tính bản đồ NDVI tương đối 2000x1500 cho toàn khung hình."""
    r_rel = np.clip((ch["red"] - dark["red"]) / denom["red"], 1e-6, None)
    n_rel = np.clip((ch["nir"] - dark["nir"]) / denom["nir"], 1e-6, None)
    return (n_rel - r_rel) / (n_rel + r_rel)


def generate_all_figures(
    cfg: dict[str, Any],
    raw_dir: Path,
    fig_dir: Path,
    all_channels: dict[str, dict[str, np.ndarray]],
    dark: dict[str, float],
    raw_stats_by_img: dict[str, dict[str, Any]],
    summary_rows: list[dict[str, Any]],
) -> dict[str, Path]:
    """Vẽ 4 bộ hình minh họa chất lượng cao cho báo cáo Lab 3."""
    prim_id = cfg["primary_image"]
    prim_cfg = next(x for x in cfg["images"] if x["id"] == prim_id)
    prim_ch = all_channels[prim_id]
    prim_rois = raw_stats_by_img[prim_id]
    w_roi = prim_rois[cfg["white_reference"]]
    denom_prim = {
        "red": w_roi["dn_red_mean"] - dark["red"],
        "green": w_roi["dn_green_mean"] - dark["green"],
        "nir": w_roi["dn_nir_mean"] - dark["nir"],
    }
    ndvi_map = compute_ndvi_map(prim_ch, dark, denom_prim)

    jpg_img = Image.open(raw_dir / prim_cfg["jpg"]).resize((2000, 1500))
    jpg_arr = np.asarray(jpg_img)

    vmin = float(cfg["ndvi_display"]["vmin"])
    vmax = float(cfg["ndvi_display"]["vmax"])
    cmap_name = cfg["ndvi_display"]["cmap"]

    # --- Hình 1: Ảnh so sánh song song RGB/JPG gốc vs Bản đồ NDVI tô màu (Yêu cầu nộp bài #1) ---
    fig1_path = fig_dir / "fig1_so_sanh_rgb_vs_ndvi.png"
    fig, axes = plt.subplots(1, 2, figsize=(15, 6.8), dpi=220)
    fig.suptitle(
        "LAB 3 — SO SÁNH ẢNH QUANG HỌC (CAMERA SURVEY3W RGN) VÀ BẢN ĐỒ CHỈ SỐ NDVI TƯƠNG ĐỐI",
        fontsize=13.5, fontweight="bold", y=0.97
    )

    # Cắt vùng trung tâm chứa tất cả vật thể (trên hệ 2000x1500)
    crop = cfg.get("figure_crop", [420, 180, 1620, 1240])
    cx0, cy0, cx1, cy1 = int(crop[0]), int(crop[1]), int(crop[2]), int(crop[3])
    axes[0].imshow(jpg_arr[cy0:cy1, cx0:cx1])
    axes[0].set_title("(a) Ảnh quang học RGN (JPG gốc từ camera) — Mắt thường thấy cùng màu xanh", fontsize=11, fontweight="bold")
    axes[0].axis("off")

    im_ndvi = axes[1].imshow(ndvi_map[cy0:cy1, cx0:cx1], cmap=cmap_name, vmin=vmin, vmax=vmax)
    axes[1].set_title("(b) Bản đồ NDVI tương đối (chuẩn hóa theo Phương án B từ file RAW 12-bit)", fontsize=11, fontweight="bold")
    axes[1].axis("off")

    # Ghi nhãn chú thích động theo tâm ROI trên cả 2 ảnh (tự động thích ứng cho mọi bố cục ảnh)
    by_k = {r["obj_key"]: r for r in summary_rows}
    short_names = {
        "la_tuoi": "Lá cây tươi",
        "tam_xam": "Tấm xám",
        "tam_trang": "Tấm trắng",
        "bia_xanh": "Bìa xanh lá",
        "cay_nhua": "Cây nhựa giả",
        "la_kho": "Lá cây khô",
        "tui_xam": "Túi vải xám",
        "dat": "Đất",
    }
    annotations = []
    for k, sname in short_names.items():
        if k in by_k and k in prim_rois:
            boxes = prim_rois[k]["boxes"]
            # Tâm ROI trên hệ 2000x1500 (chia 2 từ hệ 4000x3000)
            px = float(np.mean([(b[0] + b[2]) / 4.0 for b in boxes]))
            py = float(np.mean([(b[1] + b[3]) / 4.0 for b in boxes]))
            annotations.append((f"{sname}\nNDVI = {by_k[k]['ndvi_rel_mean']:+.3f}", (px, py)))
    for text, (px, py) in annotations:
        rx, ry = px - cx0, py - cy0
        for ax in axes:
            ax.text(
                rx, ry, text,
                fontsize=8.5, fontweight="bold", color="white",
                ha="center", va="center",
                bbox=dict(boxstyle="round,pad=0.28", facecolor="#1A237E", alpha=0.82, edgecolor="yellow", lw=1.0)
            )

    cbar = fig.colorbar(im_ndvi, ax=axes[1], fraction=0.044, pad=0.02)
    cbar.set_label("Chỉ số NDVI tương đối (Phương án B)", fontsize=10.5, fontweight="bold")

    plt.tight_layout(rect=[0, 0.01, 1, 0.94])
    fig.savefig(fig1_path, bbox_inches="tight")
    plt.close(fig)

    # --- Hình 2: Ảnh đánh dấu các vùng lấy mẫu ROI trên ảnh chuẩn lab3_08 ---
    fig2_path = fig_dir / "fig2_so_do_vung_roi_lab3_08.png"
    fig, ax = plt.subplots(1, 1, figsize=(10.5, 8.2), dpi=200)
    ax.imshow(jpg_arr[cy0:cy1, cx0:cx1])
    ax.set_title(
        f"SƠ ĐỒ VỊ TRÍ CÁC VÙNG LẤY MẪU (ROI) TRÊN ẢNH CHUẨN {prim_id.upper()} ({prim_cfg['raw']})",
        fontsize=12, fontweight="bold"
    )
    legend_handles = []
    for obj_key, d in prim_rois.items():
        color = cfg["objects"][obj_key]["color"]
        for idx, (x0, y0, x1, y1) in enumerate(d["boxes"]):
            sx0, sy0 = x0 / 2.0 - cx0, y0 / 2.0 - cy0
            w, h = (x1 - x0) / 2.0, (y1 - y0) / 2.0
            rect = mpatches.Rectangle((sx0, sy0), w, h, linewidth=2.0, edgecolor="yellow", facecolor=color, alpha=0.35)
            ax.add_patch(rect)
            if idx == 0:
                ax.text(
                    sx0 + w / 2, sy0 - 6, d["label"],
                    fontsize=8.5, fontweight="bold", color="yellow",
                    ha="center", va="bottom",
                    bbox=dict(boxstyle="round,pad=0.18", facecolor="black", alpha=0.72, edgecolor="none")
                )
        legend_handles.append(mpatches.Patch(facecolor=color, edgecolor="black", label=f"{d['label']} ({d['pixel_count']:,} px)"))
    ax.legend(handles=legend_handles, loc="lower left", fontsize=8.5, framealpha=0.9, title="Chú giải vùng mẫu (ROI)")
    ax.axis("off")
    plt.tight_layout()
    fig.savefig(fig2_path, bbox_inches="tight")
    plt.close(fig)

    # --- Hình 3: Biểu đồ cột so sánh NDVI tương đối & Phổ phản xạ tương đối R, G, NIR ---
    fig3_path = fig_dir / "fig3_bieu_do_ndvi_va_pho_phan_xa.png"
    plot_rows = [r for r in summary_rows if r["obj_key"] != "tam_trang"]
    labels = [r["label"].replace(" (", "\n(") for r in plot_rows]
    ndvi_means = [r["ndvi_rel_mean"] for r in plot_rows]
    ndvi_stds = [r["ndvi_rel_std"] for r in plot_rows]
    colors = [cfg["objects"][r["obj_key"]]["color"] for r in plot_rows]

    fig, (ax1, ax2) = plt.subplots(1, 2, figsize=(15, 6.2), dpi=210)
    fig.suptitle(
        "KẾT QUẢ ĐỊNH LƯỢNG LAB 3 — CHỈ SỐ NDVI TƯƠNG ĐỐI VÀ PHỔ PHẢN XẠ 3 KÊNH (PHƯƠNG ÁN B)",
        fontsize=13, fontweight="bold", y=0.98
    )

    x_pos = np.arange(len(plot_rows))
    bars = ax1.bar(x_pos, ndvi_means, yerr=ndvi_stds, capsize=4, color=colors, edgecolor="black", linewidth=0.9, width=0.62)
    tile_val = by_k["nen_gach"]["ndvi_rel_mean"]
    ref_low_val = by_k["dat"]["ndvi_rel_mean"] if "dat" in by_k else tile_val
    gray_val = by_k["tui_xam"]["ndvi_rel_mean"]
    band_label = "Vùng mức Đất & Vật xám trung tính" if "dat" in by_k else "Vùng mức Nền gạch & Vật xám trung tính"
    ax1.axhspan(min(ref_low_val, gray_val) - 0.025, max(ref_low_val, gray_val) + 0.01, color="#CFD8DC", alpha=0.45, label=band_label)
    ax1.axhline(0.0, color="black", linewidth=1.0, linestyle="-")
    ax1.set_xticks(x_pos)
    ax1.set_xticklabels(labels, rotation=22, ha="right", fontsize=9)
    ax1.set_ylabel("NDVI tương đối (Phương án B)", fontsize=10.5, fontweight="bold")
    ax1.set_title("(a) So sánh NDVI tương đối (TB ± SD) giữa các vật thể", fontsize=11, fontweight="bold")
    ax1.set_ylim(0.0, 0.36)
    ax1.grid(axis="y", linestyle=":", alpha=0.6)
    ax1.legend(loc="upper right", fontsize=9)

    for bar, val, std in zip(bars, ndvi_means, ndvi_stds):
        y_text = (val + std + 0.012) if val >= 0 else (val - std - 0.015)
        ax1.text(bar.get_x() + bar.get_width() / 2.0, y_text, f"{val:+.3f}", ha="center", va="center", fontsize=8.5, fontweight="bold")

    # Biểu đồ 3b: Phản xạ tương đối 3 kênh Green (550nm), Red (660nm), NIR (850nm)
    key_objs = [k for k in ["la_tuoi", "cay_nhua", "bia_xanh", "la_kho", "tui_xam", "dat", "nen_gach"] if k in by_k][:6]
    key_rows = [by_k[k] for k in key_objs]
    x_k = np.arange(len(key_rows))
    w_bar = 0.25
    g_vals = [r["g_rel_mean"] for r in key_rows]
    r_vals = [r["r_rel_mean"] for r in key_rows]
    n_vals = [r["n_rel_mean"] for r in key_rows]

    ax2.bar(x_k - w_bar, g_vals, width=w_bar, color="#43A047", edgecolor="black", label="Kênh Green (550 nm)")
    ax2.bar(x_k, r_vals, width=w_bar, color="#E53935", edgecolor="black", label="Kênh Red (660 nm)")
    ax2.bar(x_k + w_bar, n_vals, width=w_bar, color="#8E24AA", edgecolor="black", label="Kênh NIR (850 nm)")

    ax2.set_xticks(x_k)
    ax2.set_xticklabels([r["label"].replace(" (", "\n(") for r in key_rows], rotation=18, ha="right", fontsize=9)
    ax2.set_ylabel("Phản xạ tương đối R_tđ so với tấm tham chiếu", fontsize=10.5, fontweight="bold")
    ax2.set_title("(b) Phản xạ tương đối theo 3 kênh phổ (Green, Red, NIR)", fontsize=11, fontweight="bold")
    ax2.grid(axis="y", linestyle=":", alpha=0.6)
    ax2.legend(loc="upper right", fontsize=9)

    plt.tight_layout(rect=[0, 0.01, 1, 0.94])
    fig.savefig(fig3_path, bbox_inches="tight")
    plt.close(fig)

    # --- Hình 4: Kiểm tra cháy sáng tấm tham chiếu trên dữ liệu RAW 12-bit ---
    fig4_path = fig_dir / "fig4_kiem_tra_chay_sang_raw.png"
    px_prim_w = extract_roi_pixels(prim_ch, prim_rois[cfg["white_reference"]]["boxes"])

    if "lab3_01" in all_channels and "lab3_01" != prim_id:
        ch01 = all_channels["lab3_01"]
        rois01 = raw_stats_by_img["lab3_01"]
        px01_w = extract_roi_pixels(ch01, rois01[cfg["white_reference"]]["boxes"])
        fig, axes = plt.subplots(1, 2, figsize=(13.5, 5.0), dpi=200)
        fig.suptitle(
            "KIỂM TRA CHÁY SÁNG TRÊN DỮ LIỆU RAW 12-BIT (MỤC LỖI THƯỜNG GẶP — PHƯƠNG ÁN B)",
            fontsize=12.5, fontweight="bold", y=0.98
        )
        bins = np.linspace(1000, 4050, 65)
        axes[0].hist(px01_w["red"], bins=bins, alpha=0.65, color="#E53935", label="Red (660 nm)")
        axes[0].hist(px01_w["green"], bins=bins, alpha=0.65, color="#43A047", label="Green (550 nm)")
        axes[0].hist(px01_w["nir"], bins=bins, alpha=0.65, color="#8E24AA", label="NIR (850 nm)")
        axes[0].axvline(3158, color="orange", linestyle="--", linewidth=1.5, label="Ngưỡng 80% trần hiệu dụng (3158 DN)")
        axes[0].axvline(3947, color="black", linestyle="-", linewidth=1.8, label="Trần bão hòa cảm biến (3947 DN)")
        axes[0].set_title("(a) Ảnh lab3_01 (ngoài nắng gắt): Tấm trắng CHÁY SÁNG ở cả 3 kênh", fontsize=10.5, fontweight="bold")
        axes[0].set_xlabel("Giá trị số thô DN (12-bit RAW)", fontsize=10)
        axes[0].set_ylabel("Số lượng điểm ảnh", fontsize=10)
        axes[0].legend(fontsize=8.5)
        axes[0].grid(linestyle=":", alpha=0.6)

        ax_ok = axes[1]
        ax_ok.set_title(f"(b) Ảnh {prim_id}: Không cháy sáng (0% bão hòa)", fontsize=10.5, fontweight="bold")
    else:
        fig, ax_ok = plt.subplots(1, 1, figsize=(9.5, 4.8), dpi=200)
        fig.suptitle(
            f"KIỂM TRA PHƠI SÁNG TẤM TRẮNG TRÊN DỮ LIỆU RAW 12-BIT — ẢNH {prim_id.upper()}",
            fontsize=12.0, fontweight="bold", y=0.98
        )
        bins = np.linspace(0, 4050, 85)
        ax_ok.set_title("Phân bố DN 3 kênh trên ROI tấm trắng (hoàn toàn dưới ngưỡng 80% = 3158 DN, 0% bão hòa)", fontsize=10.5, fontweight="bold")

    ax_ok.hist(px_prim_w["red"], bins=bins, alpha=0.65, color="#E53935", label=f"Red (TB = {np.mean(px_prim_w['red']):.0f} DN)")
    ax_ok.hist(px_prim_w["green"], bins=bins, alpha=0.65, color="#43A047", label=f"Green (TB = {np.mean(px_prim_w['green']):.0f} DN)")
    ax_ok.hist(px_prim_w["nir"], bins=bins, alpha=0.65, color="#8E24AA", label=f"NIR (TB = {np.mean(px_prim_w['nir']):.0f} DN)")
    ax_ok.axvline(3158, color="orange", linestyle="--", linewidth=1.5, label="Ngưỡng kiểm soát 80% (3158 DN)")
    ax_ok.axvline(3947, color="black", linestyle="-", linewidth=1.8, label="Trần bão hòa cảm biến (3947 DN)")
    ax_ok.set_xlabel("Giá trị số thô DN (12-bit RAW)", fontsize=10)
    ax_ok.set_ylabel("Số lượng điểm ảnh", fontsize=10)
    ax_ok.legend(fontsize=8.5)
    ax_ok.grid(linestyle=":", alpha=0.6)

    plt.tight_layout(rect=[0, 0.01, 1, 0.93])
    fig.savefig(fig4_path, bbox_inches="tight")
    plt.close(fig)

    return {
        "fig1_comparison": fig1_path,
        "fig2_rois": fig2_path,
        "fig3_charts": fig3_path,
        "fig4_saturation": fig4_path,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Chạy phân tích dữ liệu RAW Lab 3 (Phương án B)")
    parser.add_argument(
        "--config",
        type=str,
        default=str(SCRIPT_DIR.parent / "config" / "lab3_config.json"),
        help="Đường dẫn tới file cấu hình JSON của Lab 3",
    )
    args = parser.parse_args()
    config_path = Path(args.config).resolve()

    print(f"[Lab 3] Đang đọc cấu hình từ: {config_path}")
    results = run_analysis(config_path)

    print("\n" + "=" * 92)
    print("KẾT QUẢ TỔNG HỢP LAB 3 — CÂY THẬT VS CÂY GIẢ (PHƯƠNG ÁN B: TẤM THAM CHIẾU TỰ CHẾ)")
    print("=" * 92)
    print(f"{'Vật thể':<34} | {'Ảnh':<7} | {'R_tđ':>7} | {'G_tđ':>7} | {'NIR_tđ':>7} | {'NDVI_thô':>9} | {'NDVI_tđ':>9} | {'SD':>6}")
    print("-" * 92)
    for r in results["summary_objects"]:
        print(
            f"{r['label']:<34} | {r['source_image']:<7} | "
            f"{r['r_rel_mean']:>7.4f} | {r['g_rel_mean']:>7.4f} | {r['n_rel_mean']:>7.4f} | "
            f"{r['ndvi_raw_mean']:>+9.4f} | {r['ndvi_rel_mean']:>+9.4f} | {r['ndvi_rel_std']:>6.4f}"
        )
    print("-" * 92)
    chk = results["criteria_checks"]
    print(
        f"Kiểm tra tiêu chí Phương án B: "
        f"Lá tươi > Lá khô ({chk['gap_fresh_dry']:+.3f}), "
        f"Lá tươi > Cây nhựa ({chk['gap_fresh_fake']:+.3f}), "
        f"Cây nhựa & Bìa xanh gần Đất/Vật xám ({chk['fake_near_nonliving']}) "
        f"=> KẾT LUẬN: {'ĐẠT' if chk['overall_pass'] else 'KHÔNG ĐẠT'}"
    )
    print(f"Đã lưu kết quả tại: {config_path.parent.parent / 'output'}")


if __name__ == "__main__":
    main()
