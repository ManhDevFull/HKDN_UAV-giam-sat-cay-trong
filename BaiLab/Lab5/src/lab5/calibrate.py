"""Chuẩn hóa phản xạ tương đối theo Phương án B (trừ dark frame + chia tấm trắng) -> xuất 16-bit TIFF cho ODM."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import numpy as np
from PIL import Image

try:
    import tifffile
except ImportError:
    tifffile = None

from .qc import is_dark_frame
from .raw_reader import list_raw_jpg_pairs, split_rgn_bands, unpack_survey3_raw12


def compute_dark_means(dark_path: Path) -> Dict[str, float]:
    """Tính giá trị DN trung bình của từng kênh trên ảnh đậy nắp ống kính."""
    bands = split_rgn_bands(unpack_survey3_raw12(dark_path))
    return {
        "red": float(np.mean(bands["red"])),
        "green": float(np.mean(bands["green"])),
        "nir": float(np.mean(bands["nir"])),
    }


def compute_white_means(
    white_path: Path,
    roi: Optional[Tuple[int, int, int, int]] = None,
) -> Dict[str, float]:
    """Tính DN trung bình của tấm trắng trên vùng ROI (hoặc trung tâm ảnh nếu chưa cấu hình ROI)."""
    mosaic = unpack_survey3_raw12(white_path)
    h, w = mosaic.shape
    if roi is not None:
        x0, y0, x1, y1 = roi
        x0, y0 = x0 - (x0 % 2), y0 - (y0 % 2)
    else:
        # Mặc định lấy vùng trung tâm 20% diện tích nếu người dùng chụp cận tấm trắng
        x0, x1 = (w // 3) // 2 * 2, (2 * w // 3) // 2 * 2
        y0, y1 = (h // 3) // 2 * 2, (2 * h // 3) // 2 * 2
    bands = split_rgn_bands(mosaic[y0:y1, x0:x1])
    return {
        "red": float(np.mean(bands["red"])),
        "green": float(np.mean(bands["green"])),
        "nir": float(np.mean(bands["nir"])),
        "roi_used": [int(x0), int(y0), int(x1), int(y1)],
    }


def normalize_bands_option_b(
    bands: Dict[str, np.ndarray],
    dark: Dict[str, float],
    white: Dict[str, float],
) -> Dict[str, np.ndarray]:
    """Công thức Phương án B: R_tương_đối(c) = (DN_vật(c) - DN_tối(c)) / (DN_tấm(c) - DN_tối(c))."""
    out: Dict[str, np.ndarray] = {}
    for c in ("red", "green", "nir"):
        denom = white[c] - dark[c]
        if denom <= 0:
            raise ValueError(f"Mẫu số chuẩn hóa <= 0 ở kênh {c} (white={white[c]:.1f}, dark={dark[c]:.1f}).")
        out[c] = np.clip((bands[c] - dark[c]) / denom, 0.0, 2.5).astype(np.float32)
    return out


def calibrate_survey_images(root: Path, cfg: Dict[str, Any]) -> Dict[str, Any]:
    """Chuẩn hóa toàn bộ ảnh khảo sát trong survey/ sang 16-bit TIFF 3 kênh (Red, Green, NIR) cho ODM."""
    paths = cfg.get("paths", {})
    data_root = root / paths.get("data_dir", "data")
    out_root = root / paths.get("output_dir", "outputs")
    cal_dir = data_root / "calibration"
    srv_dir = data_root / "survey"
    out_tiff_dir = out_root / "calibrated_tiff"
    out_tiff_dir.mkdir(parents=True, exist_ok=True)

    cal_pairs = list_raw_jpg_pairs(cal_dir)
    srv_pairs = list_raw_jpg_pairs(srv_dir)
    if not srv_pairs:
        raise FileNotFoundError("Chưa có ảnh .RAW trong data/survey/ để hiệu chỉnh.")

    cal_cfg = cfg.get("calibration", {})
    roi = tuple(cal_cfg["white_panel_roi"]) if cal_cfg.get("white_panel_roi") else None
    scale = int(cal_cfg.get("output_tiff_scale", 10000))

    # Tự tìm dark frame & ảnh tấm trắng (trước/sau) nếu không chỉ định rõ trong config
    dark_path = (cal_dir / cal_cfg["dark_file"]) if cal_cfg.get("dark_file") else None
    white_paths: List[Path] = []
    for rp, _ in cal_pairs:
        if is_dark_frame(unpack_survey3_raw12(rp)):
            if dark_path is None:
                dark_path = rp
        else:
            white_paths.append(rp)

    if dark_path is None or not dark_path.exists():
        raise FileNotFoundError("Thiếu ảnh đậy nắp ống kính (dark frame) trong data/calibration/.")
    if not white_paths:
        raise FileNotFoundError("Thiếu ảnh tấm tham chiếu trắng trong data/calibration/.")

    dark = compute_dark_means(dark_path)
    white_before_p = (cal_dir / cal_cfg["white_before_file"]) if cal_cfg.get("white_before_file") else white_paths[0]
    white_after_p = (cal_dir / cal_cfg["white_after_file"]) if cal_cfg.get("white_after_file") else white_paths[-1]
    w_before = compute_white_means(white_before_p, roi=roi)
    w_after = compute_white_means(white_after_p, roi=roi)

    exported: List[Dict[str, Any]] = []
    n_srv = len(srv_pairs)
    for idx, (rp, jp) in enumerate(srv_pairs):
        # Nội suy tuyến tính giữa tấm trắng trước và sau phiên chụp
        t = (idx / (n_srv - 1)) if n_srv > 1 else 0.0
        w_interp = {
            c: (1.0 - t) * w_before[c] + t * w_after[c]
            for c in ("red", "green", "nir")
        }
        bands = split_rgn_bands(unpack_survey3_raw12(rp))
        rel = normalize_bands_option_b(bands, dark, w_interp)

        # Đóng gói (H, W, 3) uint16 với thứ tự band [Red, Green, NIR] scaled * 10000
        stack = np.stack([rel["red"], rel["green"], rel["nir"]], axis=-1)
        u16 = np.clip(np.round(stack * scale), 0, 65535).astype(np.uint16)
        out_path = out_tiff_dir / (rp.stem + ".tif")
        if tifffile is not None:
            tifffile.imwrite(
                out_path,
                u16,
                photometric="rgb",
                metadata={"axes": "YXC", "bands": "Red(660nm),Green(550nm),NIR(850nm)", "reference_type": "tu-che", "scale": scale},
            )
        else:
            # Fallback khi máy chưa cài tifffile: lưu 8-bit RGB TIFF qua Pillow (khuyến nghị pip install tifffile để giữ 16-bit)
            u8 = np.clip(np.round(stack * 255.0), 0, 255).astype(np.uint8)
            Image.fromarray(u8, mode="RGB").save(out_path)
        exported.append({
            "raw_file": rp.name,
            "tiff_file": out_path.name,
            "interp_weight": round(t, 3),
            "r_rel_mean": round(float(np.mean(rel["red"])), 4),
            "g_rel_mean": round(float(np.mean(rel["green"])), 4),
            "n_rel_mean": round(float(np.mean(rel["nir"])), 4),
        })

    summary = {
        "reference_type": "tu-che",
        "signal_type": "relative_signal",
        "dark_file": dark_path.name,
        "dark_means_dn": {k: round(v, 2) for k, v in dark.items()},
        "white_before_file": white_before_p.name,
        "white_before_means_dn": {k: round(w_before[k], 2) for k in ("red", "green", "nir")},
        "white_after_file": white_after_p.name,
        "white_after_means_dn": {k: round(w_after[k], 2) for k in ("red", "green", "nir")},
        "output_tiff_scale": scale,
        "band_order": ["Red_660nm", "Green_550nm", "NIR_850nm"],
        "exported_count": len(exported),
        "exported_files": exported,
    }
    meta_out = out_root / "qc" / "calibration_summary.json"
    meta_out.parent.mkdir(parents=True, exist_ok=True)
    with open(meta_out, "w", encoding="utf-8") as f:
        json.dump(summary, f, ensure_ascii=False, indent=2)
    return summary
