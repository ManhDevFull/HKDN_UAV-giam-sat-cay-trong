"""Mô-đun M2.6 (Thử nghiệm) — Hiệu chỉnh nhiễu chéo kênh (NIR -> Red crosstalk) cho MAPIR Survey3W RGN.

Cơ sở vật lý:
Trên cảm biến Bayer đơn chip có kính lọc RGN (Red 660 nm, Green 550 nm, NIR 850 nm),
bộ lọc màu đỏ trên điểm ảnh Bayer (R) vẫn truyền một phần bức xạ cận hồng ngoại (NIR),
khiến kênh Red thu được bị trộn: R_meas = (1 - alpha) * R_true + alpha * NIR_true.
Hệ quả là với lá tươi (NIR rất cao, Red thực rất thấp), R_meas bị kéo lên gần bằng Green,
làm dải NDVI tương đối bị nén mạnh.

Khử nhiễu chéo tuyến tính bậc 1 (giữ bất biến với vật trung tính phổ phẳng R_rel = N_rel):
    R_corr = max((R_rel - alpha * N_rel) / (1 - alpha), 0)
"""

from __future__ import annotations

from typing import Any, Sequence

import numpy as np

DEFAULT_ALPHA = 0.25


def apply_nir_to_red_unmixing(
    red: np.ndarray,
    nir: np.ndarray,
    *,
    alpha: float = DEFAULT_ALPHA,
    min_value: float = 0.0,
) -> np.ndarray:
    """Khử rò kênh NIR -> Red bậc 1 trên tín hiệu đã chuẩn hóa (bảo toàn vật trung tính R == N)."""
    if not (0.0 <= alpha < 0.9):
        raise ValueError(f"Hệ số rò alpha phải thuộc [0.0, 0.9), nhận được: {alpha}")
    r = np.asarray(red, dtype=np.float32)
    n = np.asarray(nir, dtype=np.float32)
    if alpha == 0.0:
        return r.copy()
    corrected = (r - alpha * n) / (1.0 - alpha)
    valid = np.isfinite(r) & np.isfinite(n)
    out = np.where(valid, np.maximum(corrected, min_value), np.nan)
    return out.astype(np.float32)


def apply_crosstalk_matrix(
    rgn_stack: np.ndarray,
    crosstalk_matrix: np.ndarray | Sequence[Sequence[float]],
    *,
    min_value: float = 0.0,
) -> np.ndarray:
    """Hiệu chỉnh nhiễu chéo tổng quát bằng nghịch đảo ma trận trộn 3x3 (R, G, NIR)."""
    arr = np.asarray(rgn_stack, dtype=np.float32)
    if arr.ndim != 3 or arr.shape[2] != 3:
        raise ValueError(f"rgn_stack phải có shape (H, W, 3), nhận được: {arr.shape}")
    mat = np.asarray(crosstalk_matrix, dtype=np.float64)
    if mat.shape != (3, 3):
        raise ValueError(f"Ma trận nhiễu chéo phải có kích thước 3x3, nhận được: {mat.shape}")
    det = float(np.linalg.det(mat))
    if abs(det) < 1e-6:
        raise ValueError("Ma trận nhiễu chéo suy biến (det ~ 0), không thể nghịch đảo.")
    inv_mat = np.linalg.inv(mat).astype(np.float32)
    valid = np.isfinite(arr).all(axis=-1)
    flat = np.nan_to_num(arr, nan=0.0).reshape(-1, 3)
    unmixed = (flat @ inv_mat.T).reshape(arr.shape)
    unmixed = np.maximum(unmixed, min_value)
    unmixed[~valid] = np.nan
    return unmixed.astype(np.float32)


def compute_relative_ndvi(red: np.ndarray, nir: np.ndarray) -> np.ndarray:
    """Tính NDVI tương đối = (NIR - Red) / (NIR + Red), trả về NaN khi mẫu số <= 0."""
    r = np.asarray(red, dtype=np.float32)
    n = np.asarray(nir, dtype=np.float32)
    denom = n + r
    valid = np.isfinite(r) & np.isfinite(n) & (denom > 1e-6)
    out = np.full(r.shape, np.nan, dtype=np.float32)
    out[valid] = (n[valid] - r[valid]) / denom[valid]
    return out


def evaluate_crosstalk_sweep(
    red: np.ndarray,
    nir: np.ndarray,
    roi_boxes: dict[str, tuple[int, int, int, int]],
    *,
    alphas: Sequence[float] = (0.0, 0.15, 0.25, 0.35, 0.45),
    fresh_key: str = "la_tuoi",
    neutral_keys: Sequence[str] = ("tam_xam", "tui_vai_xam", "bia_xanh"),
) -> list[dict[str, Any]]:
    """Quét hệ số alpha và đo độ mở rộng dải NDVI tương đối giữa lá tươi và vật trung tính."""
    rows: list[dict[str, Any]] = []
    for alpha in alphas:
        r_corr = apply_nir_to_red_unmixing(red, nir, alpha=float(alpha))
        ndvi_map = compute_relative_ndvi(r_corr, nir)
        roi_means: dict[str, float] = {}
        for name, (x1, y1, x2, y2) in roi_boxes.items():
            patch = ndvi_map[y1:y2, x1:x2]
            roi_means[name] = round(float(np.nanmean(patch)), 4)
        fresh_val = roi_means.get(fresh_key)
        neutrals = [roi_means[k] for k in neutral_keys if k in roi_means]
        delta = round(fresh_val - max(neutrals), 4) if (fresh_val is not None and neutrals) else None
        rows.append({
            "alpha": float(alpha),
            "roi_ndvi_means": roi_means,
            "delta_fresh_vs_max_neutral": delta,
            "experimental": True,
        })
    return rows
