"""Unit tests cho mô-đun M2.6 — Hiệu chỉnh nhiễu chéo kênh NIR -> Red."""

from __future__ import annotations

import numpy as np
import pytest

from agriscan.calibration.crosstalk import (
    apply_crosstalk_matrix,
    apply_nir_to_red_unmixing,
    compute_relative_ndvi,
    evaluate_crosstalk_sweep,
)


def test_neutral_target_is_invariant_under_nir_to_red_unmixing():
    """Vật trung tính phổ phẳng (R_rel == N_rel) phải giữ nguyên giá trị sau khử nhiễu chéo."""
    r = np.full((8, 8), 0.50, dtype=np.float32)
    n = np.full((8, 8), 0.50, dtype=np.float32)
    r_corr = apply_nir_to_red_unmixing(r, n, alpha=0.35)
    assert np.allclose(r_corr, 0.50, atol=1e-5)
    ndvi = compute_relative_ndvi(r_corr, n)
    assert np.allclose(ndvi, 0.0, atol=1e-5)


def test_fresh_leaf_ndvi_expands_after_crosstalk_correction():
    """Lá tươi (NIR cao, Red thấp bị rò) phải có NDVI mở rộng rõ rệt khi khử rò NIR -> Red."""
    # Giả lập giống số liệu thật Lab 3: lá tươi R_rel=0.26, N_rel=0.46 -> NDVI gốc ~0.278
    r_leaf = np.full((10, 10), 0.26, dtype=np.float32)
    n_leaf = np.full((10, 10), 0.46, dtype=np.float32)
    ndvi_before = float(np.nanmean(compute_relative_ndvi(r_leaf, n_leaf)))
    r_after = apply_nir_to_red_unmixing(r_leaf, n_leaf, alpha=0.35)
    ndvi_after = float(np.nanmean(compute_relative_ndvi(r_after, n_leaf)))
    assert ndvi_after > ndvi_before + 0.15


def test_crosstalk_3x3_matrix_recovers_true_channels():
    true_rgn = np.array([[[0.10, 0.22, 0.55], [0.40, 0.40, 0.40]]], dtype=np.float32)
    mix = np.array([
        [0.70, 0.00, 0.30],
        [0.00, 1.00, 0.00],
        [0.05, 0.00, 0.95],
    ], dtype=np.float32)
    measured = np.einsum("ij,...j->...i", mix, true_rgn)
    recovered = apply_crosstalk_matrix(measured, mix)
    assert np.allclose(recovered, true_rgn, atol=1e-4)


def test_evaluate_crosstalk_sweep_reports_expanding_delta():
    red = np.full((20, 20), 0.40, dtype=np.float32)
    nir = np.full((20, 20), 0.40, dtype=np.float32)
    # Vùng lá tươi ở góc trên trái
    red[0:10, 0:10] = 0.26
    nir[0:10, 0:10] = 0.46
    sweep = evaluate_crosstalk_sweep(
        red, nir,
        {"la_tuoi": (0, 0, 10, 10), "tam_xam": (10, 10, 20, 20)},
        alphas=(0.0, 0.25, 0.35),
    )
    assert len(sweep) == 3
    assert sweep[2]["delta_fresh_vs_max_neutral"] > sweep[0]["delta_fresh_vs_max_neutral"]


def test_invalid_alpha_raises():
    with pytest.raises(ValueError):
        apply_nir_to_red_unmixing(np.ones((2, 2)), np.ones((2, 2)), alpha=0.95)
