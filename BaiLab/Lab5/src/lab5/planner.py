"""Tính toán lưới đi bộ Lab 5 (GSD, vùng phủ ảnh, bước chụp 80%, khoảng cách đường 75%, tốc độ đi bộ)."""
from __future__ import annotations

import math
from typing import Dict


def compute_survey_grid(
    pole_height_m: float = 3.0,
    area_width_m: float = 10.0,
    area_length_m: float = 10.0,
    target_forward_overlap: float = 0.80,
    target_side_overlap: float = 0.75,
    capture_interval_s: float = 3.5,
    focal_length_mm: float = 3.37,
    sensor_width_mm: float = 6.17,
    sensor_height_mm: float = 4.55,
    image_width_px: int = 4000,
    image_height_px: int = 3000,
) -> Dict[str, float | int]:
    """Tính thông số lưới đi bộ cho camera gắn sào (nadir) theo đúng 06-Bai-lab-thuc-hanh.md.

    Lưu ý: chiều rộng ảnh (4000 px) đặt vuông góc với hướng đi bộ (side overlap 75%),
    chiều cao ảnh (3000 px) đặt dọc theo hướng đi bộ (forward overlap 80%).
    """
    if pole_height_m <= 0:
        raise ValueError("pole_height_m phải > 0")
    if not (0.5 <= target_forward_overlap < 0.99 and 0.5 <= target_side_overlap < 0.99):
        raise ValueError("Overlap phải nằm trong khoảng [0.5, 0.99)")

    footprint_w_m = pole_height_m * (sensor_width_mm / focal_length_mm)
    footprint_h_m = pole_height_m * (sensor_height_mm / focal_length_mm)
    gsd_cm_px = (footprint_w_m / image_width_px) * 100.0

    forward_step_m = footprint_h_m * (1.0 - target_forward_overlap)
    line_spacing_m = footprint_w_m * (1.0 - target_side_overlap)
    max_walk_speed_m_s = forward_step_m / capture_interval_s

    num_lines = max(2, math.ceil(area_width_m / line_spacing_m) + 1)
    shots_per_line = max(2, math.ceil(area_length_m / forward_step_m) + 1)
    total_survey_shots = num_lines * shots_per_line
    # Phương án B: tấm trắng trước + sau + cuối mỗi đường đi + 1 dark frame
    est_calibration_shots = num_lines + 3
    est_duration_min = (total_survey_shots * capture_interval_s) / 60.0

    return {
        "pole_height_m": round(pole_height_m, 2),
        "area_width_m": round(area_width_m, 2),
        "area_length_m": round(area_length_m, 2),
        "gsd_cm_px": round(gsd_cm_px, 3),
        "footprint_width_m": round(footprint_w_m, 2),
        "footprint_length_m": round(footprint_h_m, 2),
        "target_forward_overlap": target_forward_overlap,
        "target_side_overlap": target_side_overlap,
        "forward_step_m": round(forward_step_m, 2),
        "line_spacing_m": round(line_spacing_m, 2),
        "capture_interval_s": capture_interval_s,
        "recommended_walk_speed_m_s": round(max_walk_speed_m_s, 2),
        "num_lines": int(num_lines),
        "shots_per_line": int(shots_per_line),
        "total_survey_shots": int(total_survey_shots),
        "recommended_calibration_shots": int(est_calibration_shots),
        "estimated_capture_minutes": round(est_duration_min, 1),
    }
