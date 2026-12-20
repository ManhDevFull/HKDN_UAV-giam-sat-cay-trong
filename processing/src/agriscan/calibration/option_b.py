"""Chuẩn hóa bức xạ Phương án B (tấm tham chiếu tự chế) & lọc GPS lỗi trước khi ghép ODM."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np

from agriscan.io.raw_reader import read_raw
from processing.raw import split_bayer_channels

EFFECTIVE_WHITE_LEVEL = 3947.0
EXPOSURE_LIMIT_FRAC = 0.80
SATURATION_DN = 3940.0
DEFAULT_VIETNAM_BOUNDS = (8.0, 24.0, 102.0, 110.5)  # (lat_min, lat_max, lon_min, lon_max)


def is_valid_gps(
    position: dict[str, Any] | None,
    *,
    vietnam_bounds: tuple[float, float, float, float] | None = DEFAULT_VIETNAM_BOUNDS,
) -> tuple[bool, str]:
    """Kiểm tra tọa độ GPS hợp lệ (chặn kinh độ/vĩ độ 0°, NaN hoặc ngoài vùng Việt Nam)."""
    if not isinstance(position, dict):
        return False, "missing_gps"
    try:
        lon = float(position.get("longitude", position.get("lon")))  # type: ignore[arg-type]
        lat = float(position.get("latitude", position.get("lat")))  # type: ignore[arg-type]
        alt = float(position.get("altitude", position.get("alt", 0.0)))
    except (TypeError, ValueError):
        return False, "non_numeric_gps"

    if not all(np.isfinite([lon, lat, alt])):
        return False, "non_finite_gps"
    if abs(lon) < 0.05 or abs(lat) < 0.05:
        return False, "zero_longitude_or_latitude"
    if not (-180.0 <= lon <= 180.0 and -90.0 <= lat <= 90.0):
        return False, "out_of_wgs84_bounds"
    if vietnam_bounds is not None:
        lat_min, lat_max, lon_min, lon_max = vietnam_bounds
        if not (lat_min <= lat <= lat_max and lon_min <= lon <= lon_max):
            return False, "outside_vietnam_bounds"
    return True, "valid"


def _extract_rgn_planes(raw_path: Path, survey_metadata: dict | None = None) -> tuple[dict[str, np.ndarray], dict[str, Any]]:
    mosaic, info = read_raw(raw_path, survey_metadata=survey_metadata)
    pattern = info.get("cfa_pattern", "RGGB")
    channels = split_bayer_channels(mosaic, pattern)
    rgn = {
        "red": channels["R"].astype(np.float32),
        "green": (channels["G1"].astype(np.float32) + channels["G2"].astype(np.float32)) / 2.0,
        "nir": channels["B"].astype(np.float32),
    }
    return rgn, info


def inspect_panel_exposure(
    rgn_planes: dict[str, np.ndarray],
    *,
    roi: tuple[int, int, int, int] | None = None,
    white_level: float = EFFECTIVE_WHITE_LEVEL,
    limit_frac: float = EXPOSURE_LIMIT_FRAC,
    sat_dn: float = SATURATION_DN,
) -> dict[str, Any]:
    """Kiểm tra cháy sáng tấm trắng (< 80% trần hiệu dụng) theo yêu cầu Phương án B."""
    limit_dn = white_level * limit_frac
    per_band: dict[str, dict[str, float]] = {}
    max_over80 = 0.0
    max_clipped = 0.0
    for band_name in ("red", "green", "nir"):
        arr = rgn_planes[band_name]
        if roi is not None:
            x1, y1, x2, y2 = roi
            # Ảnh tách Bayer có kích thước bằng 1/2 kích thước gốc 4000x3000
            arr = arr[y1 // 2 : y2 // 2, x1 // 2 : x2 // 2]
        over80_pct = float(np.mean(arr >= limit_dn) * 100.0)
        clipped_pct = float(np.mean(arr >= sat_dn) * 100.0)
        max_over80 = max(max_over80, over80_pct)
        max_clipped = max(max_clipped, clipped_pct)
        per_band[band_name] = {
            "mean_dn": round(float(np.mean(arr)), 2),
            "p99_dn": round(float(np.percentile(arr, 99)), 2),
            "max_dn": round(float(np.max(arr)), 2),
            "over80_pct": round(over80_pct, 3),
            "clipped_pct": round(clipped_pct, 3),
        }
    if max_clipped > 0.1:
        qc_status = "FAIL_CLIPPED"
    elif max_over80 > 1.0:
        qc_status = "WARN_>80%"
    else:
        qc_status = "PASS"
    return {
        "qc": qc_status,
        "limit_dn": round(limit_dn, 1),
        "max_over80_pct": round(max_over80, 3),
        "max_clipped_pct": round(max_clipped, 3),
        "bands": per_band,
    }


def _default_center_roi(rgn_planes: dict[str, np.ndarray]) -> tuple[int, int, int, int]:
    """Lấy ROI trung tâm 30% bề mặt tấm trắng (theo tọa độ gốc full-frame)."""
    h_half, w_half = rgn_planes["red"].shape
    w, h = w_half * 2, h_half * 2
    return (int(w * 0.30), int(h * 0.25), int(w * 0.70), int(h * 0.75))


def discover_option_b_calibration(
    survey_dir: Path,
    metadata: dict[str, Any] | None = None,
    *,
    white_panel_roi: tuple[int, int, int, int] | None = None,
) -> dict[str, Any] | None:
    """Tự động phát hiện ảnh dark frame và tấm trắng trước/sau trong survey_dir/calibration/ hoặc metadata.json."""
    cal_meta = (metadata or {}).get("calibration") or {}
    cal_dir = survey_dir / "calibration"

    def _resolve(key: str) -> Path | None:
        val = cal_meta.get(key)
        if not val:
            return None
        p = Path(val)
        if not p.is_absolute():
            p = survey_dir / p
        return p if p.is_file() else None

    dark_path = _resolve("dark") or _resolve("dark_frame")
    before_path = _resolve("before") or _resolve("white_before")
    after_path = _resolve("after") or _resolve("white_after")

    # Nếu metadata không chỉ rõ hoặc file chưa khớp, tự quét thư mục calibration/*.RAW
    if cal_dir.is_dir() and (before_path is None or dark_path is None):
        cal_raws = sorted(p for p in cal_dir.iterdir() if p.is_file() and p.suffix.lower() == ".raw")
        whites: list[Path] = []
        for p in cal_raws:
            rgn, _ = _extract_rgn_planes(p, survey_metadata=metadata)
            mean_all = (float(rgn["red"].mean()) + float(rgn["green"].mean()) + float(rgn["nir"].mean())) / 3.0
            if mean_all < 50.0:
                if dark_path is None:
                    dark_path = p
            else:
                whites.append(p)
        if before_path is None and whites:
            before_path = whites[0]
        if after_path is None and len(whites) >= 2:
            after_path = whites[-1]

    if before_path is None and after_path is None:
        return None
    if before_path is None:
        before_path = after_path
    if after_path is None:
        after_path = before_path

    # Tính nền tối thực tế (hoặc fallback = 0 nếu chưa có dark frame)
    if dark_path is not None and dark_path.is_file():
        dark_rgn, _ = _extract_rgn_planes(dark_path, survey_metadata=metadata)
        dark_means = {k: round(float(dark_rgn[k].mean()), 3) for k in ("red", "green", "nir")}
        dark_source = dark_path.relative_to(survey_dir).as_posix()
    else:
        dark_means = {"red": 0.0, "green": 0.0, "nir": 0.0}
        dark_source = "none_fallback_zero"

    assert before_path is not None and after_path is not None
    rgn_before, _ = _extract_rgn_planes(before_path, survey_metadata=metadata)
    roi = white_panel_roi or _default_center_roi(rgn_before)
    qc_before = inspect_panel_exposure(rgn_before, roi=roi)

    if after_path == before_path:
        rgn_after = rgn_before
        qc_after = qc_before
    else:
        rgn_after, _ = _extract_rgn_planes(after_path, survey_metadata=metadata)
        qc_after = inspect_panel_exposure(rgn_after, roi=roi)

    net_before = {k: max(qc_before["bands"][k]["mean_dn"] - dark_means[k], 1.0) for k in ("red", "green", "nir")}
    net_after = {k: max(qc_after["bands"][k]["mean_dn"] - dark_means[k], 1.0) for k in ("red", "green", "nir")}

    warnings_list: list[str] = []
    for tag, qc_item in (("before", qc_before), ("after", qc_after)):
        if qc_item["qc"] != "PASS":
            warnings_list.append(
                f"Tấm trắng ({tag}) cảnh báo phơi sáng {qc_item['qc']}: "
                f"over80={qc_item['max_over80_pct']}%, clipped={qc_item['max_clipped_pct']}%"
            )

    return {
        "enabled": True,
        "reference_type": "tu-che",
        "signal_type": "relative_signal",
        "roi": list(roi),
        "dark_file": dark_source,
        "dark_means_dn": dark_means,
        "white_before_file": before_path.relative_to(survey_dir).as_posix(),
        "white_after_file": after_path.relative_to(survey_dir).as_posix(),
        "white_before_net_dn": {k: round(v, 2) for k, v in net_before.items()},
        "white_after_net_dn": {k: round(v, 2) for k, v in net_after.items()},
        "qc_before": qc_before,
        "qc_after": qc_after,
        "warnings": warnings_list,
    }


def apply_option_b_normalization(
    channels: dict[str, np.ndarray],
    cal_info: dict[str, Any],
    *,
    weight: float = 0.5,
    white_level: float = 4095.0,
) -> np.ndarray:
    """Chuẩn hóa 1 ảnh khảo sát theo Phương án B: (DN - Dark) / White_interp(w) -> mảng (H/2, W/2, 3) float32."""
    w = float(np.clip(weight, 0.0, 1.0))
    dark = cal_info["dark_means_dn"]
    wb = cal_info["white_before_net_dn"]
    wa = cal_info["white_after_net_dn"]

    r_raw = channels["R"].astype(np.float32)
    g_raw = (channels["G1"].astype(np.float32) + channels["G2"].astype(np.float32)) / 2.0
    n_raw = channels["B"].astype(np.float32)

    r_sat = channels["R"] >= white_level
    g_sat = (channels["G1"] >= white_level) | (channels["G2"] >= white_level)
    n_sat = channels["B"] >= white_level

    w_red = (1.0 - w) * wb["red"] + w * wa["red"]
    w_green = (1.0 - w) * wb["green"] + w * wa["green"]
    w_nir = (1.0 - w) * wb["nir"] + w * wa["nir"]

    r_rel = np.maximum(r_raw - dark["red"], 0.0) / max(w_red, 1.0)
    g_rel = np.maximum(g_raw - dark["green"], 0.0) / max(w_green, 1.0)
    n_rel = np.maximum(n_raw - dark["nir"], 0.0) / max(w_nir, 1.0)

    r_rel[r_sat] = np.nan
    g_rel[g_sat] = np.nan
    n_rel[n_sat] = np.nan
    return np.stack([r_rel, g_rel, n_rel], axis=-1).astype(np.float32)
