"""Extract Lab 4 ROI measurements from RAW + dark frames and generate QC reports (Group A).

Outputs in ``--out-dir``:
1. ``roi_measurements.csv`` — exact 14 columns required by ``BaiLab/Lab4/scripts/analyze_lab4.py``.
   Missing RAW / dark frame / ROI values are left empty (null), NEVER fabricated.
2. ``roi_measurements_complete.csv`` — written only if any row is incomplete, containing only
   complete rows ready for ``analyze_lab4.py``.
3. ``qc_by_capture.csv`` — 1 row per physical capture (1 RAW+JPG pair = 1 capture) with
   saturation percentages, pairing status, dark-frame matching status, and warnings.
4. ``qc_summary.md`` — concise Markdown QC summary to report white-target saturation and
   missing-file findings to the instructor.

Original RAW/JPG files are strictly opened read-only and never modified.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from lab4_io import (  # noqa: E402
    DEFAULT_BAND_TO_CFA,
    DEFAULT_CFA_PATTERN,
    OBSERVED_SURVEY3W_MAX_DN,
    OBSERVED_SURVEY3W_PLATEAU_DN,
    CaptureRecord,
    apply_manifest_overrides,
    build_raw_preview,
    decode_raw_checked,
    discover_captures,
    discover_dark_frames,
    extract_full_frame_cfa_means,
    extract_roi_cfa_pixels,
    load_manifest_overrides,
    match_dark_frames,
    save_roi_overlay,
)

# Exact 14 columns required by BaiLab/Lab4/scripts/analyze_lab4.py (REQUIRED_COLUMNS)
ROI_CSV_COLUMNS = [
    "image",
    "date",
    "session",
    "unit_id",
    "group",
    "plant_red_mean",
    "plant_nir_mean",
    "white_red_mean",
    "white_nir_mean",
    "dark_red_mean",
    "dark_nir_mean",
    "white_over80_red",
    "white_over80_green",
    "white_over80_nir",
]

QC_CSV_COLUMNS = [
    "capture_id",
    "raw_file",
    "jpg_file",
    "pair_status",
    "date",
    "date_source",
    "session",
    "session_source",
    "cluster_id",
    "cluster_match_source",
    "dark_file",
    "dark_match_status",
    "bit_depth",
    "max_dn_used",
    "max_dn_source",
    "threshold_80_dn",
    "white_pixel_count_red",
    "white_red_mean",
    "white_green_mean",
    "white_nir_mean",
    "white_max_red",
    "white_max_green",
    "white_max_nir",
    "white_over80_red",
    "white_over80_green",
    "white_over80_nir",
    "white_over80_max_pct",
    "white_over_plateau3871_max_pct",
    "is_over80",
    "dark_red_mean",
    "dark_nir_mean",
    "exif_iso",
    "exif_exposure_s",
    "exif_model",
    "qc_status",
    "warnings",
]


def _fmt(val: float | int | None, digits: int = 6) -> str:
    if val is None:
        return ""
    if isinstance(val, int) and not isinstance(val, bool):
        return str(val)
    if isinstance(val, float):
        if not np.isfinite(val):
            return ""
        return f"{val:.{digits}f}"
    return str(val)


def _resolve_cluster(
    capture: CaptureRecord,
    clusters: dict[str, dict[str, Any]],
    *,
    manifest_override: dict[str, str] | None,
    default_cluster: str | None,
) -> tuple[str | None, dict[str, Any] | None, str]:
    """Match a capture to an ROI cluster without guessing silently."""
    # Priority 1: explicit cluster_id in manifest CSV
    if manifest_override and manifest_override.get("cluster_id"):
        cid = manifest_override["cluster_id"]
        if cid in clusters:
            return cid, clusters[cid], "manifest"
        return cid, None, "manifest_cluster_not_found"

    # Priority 2: explicit assigned_images list inside a cluster
    cap_keys = {capture.capture_id}
    if capture.raw_path is not None:
        cap_keys.add(capture.raw_path.name)
        cap_keys.add(capture.raw_path.stem)
    if capture.jpg_path is not None:
        cap_keys.add(capture.jpg_path.name)
        cap_keys.add(capture.jpg_path.stem)

    for cid, cdata in clusters.items():
        assigned = set(cdata.get("assigned_images") or [])
        if cap_keys & assigned:
            return cid, cdata, "assigned_images"

    # Priority 3: match_dates (and optional match_sessions) inside a cluster
    if capture.date:
        date_matches: list[tuple[str, dict[str, Any]]] = []
        for cid, cdata in clusters.items():
            m_dates = set(cdata.get("match_dates") or [])
            if capture.date not in m_dates:
                continue
            m_sessions = [str(s).lower() for s in (cdata.get("match_sessions") or [])]
            if m_sessions and (capture.session is None or capture.session.lower() not in m_sessions):
                continue
            date_matches.append((cid, cdata))
        if len(date_matches) == 1:
            return date_matches[0][0], date_matches[0][1], "match_dates"
        if len(date_matches) > 1:
            return None, None, "ambiguous_date_cluster"

    # Priority 4: explicit CLI --default-cluster
    if default_cluster:
        if default_cluster in clusters:
            return default_cluster, clusters[default_cluster], "cli_default_cluster"
        return default_cluster, None, "default_cluster_not_found"

    return None, None, "unassigned"


def _resolve_max_dn(
    raw_meta: dict[str, Any],
    cfg_camera: dict[str, Any],
    *,
    cli_bit_depth: int | None,
    cli_max_dn: float | None,
) -> tuple[int | None, float | None, str]:
    """Resolve (bit_depth, max_dn, source) cleanly without undocumented hardcoding."""
    if cli_max_dn is not None:
        bd = cli_bit_depth or cfg_camera.get("bit_depth") or raw_meta.get("bit_depth")
        return (int(bd) if bd is not None else None), float(cli_max_dn), "cli_max_dn"

    if cli_bit_depth is not None:
        return int(cli_bit_depth), float((1 << int(cli_bit_depth)) - 1), "cli_bit_depth"

    if cfg_camera.get("max_dn") is not None:
        bd = cfg_camera.get("bit_depth") or raw_meta.get("bit_depth")
        return (int(bd) if bd is not None else None), float(cfg_camera["max_dn"]), "config_max_dn"

    if cfg_camera.get("bit_depth") is not None:
        bd = int(cfg_camera["bit_depth"])
        return bd, float((1 << bd) - 1), "config_bit_depth"

    wl = raw_meta.get("white_level")
    bd = raw_meta.get("bit_depth")
    if isinstance(wl, (int, float)) and wl > 0:
        decoder = raw_meta.get("decoder", "unknown")
        return (
            int(bd) if bd is not None else None,
            float(wl),
            f"decoder:{decoder}",
        )

    return None, None, "unknown"


def _compute_dark_means(
    dark_paths: list[Path],
    *,
    dark_mode: str,
    white_boxes: list[list[int]] | None,
    raw_width: int,
    raw_height: int,
    cfa_pattern: str,
    band_to_cfa: dict[str, str],
    full_cache: dict[Path, dict[str, float]],
    mosaic_cache: dict[Path, np.ndarray],
) -> dict[str, float]:
    """Compute mean dark level across one or more dark RAW files."""
    per_file: list[dict[str, float]] = []
    for dp in dark_paths:
        if dark_mode == "full_frame":
            if dp not in full_cache:
                dmosaic, _ = decode_raw_checked(dp, width=raw_width, height=raw_height)
                full_cache[dp] = extract_full_frame_cfa_means(
                    dmosaic, cfa_pattern=cfa_pattern, band_to_cfa=band_to_cfa
                )
            per_file.append(full_cache[dp])
        else:
            if dp not in mosaic_cache:
                dmosaic, _ = decode_raw_checked(dp, width=raw_width, height=raw_height)
                mosaic_cache[dp] = dmosaic
            assert white_boxes
            pix = extract_roi_cfa_pixels(
                mosaic_cache[dp], white_boxes, cfa_pattern=cfa_pattern, band_to_cfa=band_to_cfa
            )
            per_file.append({k: float(np.mean(v)) for k, v in pix.items()})

    return {
        band: float(np.mean([d[band] for d in per_file]))
        for band in ("red", "green", "nir")
    }


def _write_qc_markdown(
    out_path: Path,
    *,
    raw_dir: Path,
    dark_dir: Path | None,
    roi_config_path: Path,
    qc_rows: list[dict[str, Any]],
    total_roi_rows: int,
    complete_roi_rows: int,
    over80_flag_ratio: float,
    sat_fraction: float,
    cfa_pattern: str,
    band_to_cfa: dict[str, str],
    dark_mode: str,
    roi_csv_path: Path,
    complete_csv_path: Path | None,
) -> None:
    total = len(qc_rows)
    n_paired = sum(1 for r in qc_rows if str(r["pair_status"]).startswith("PAIRED_"))
    n_missing_jpg = sum(1 for r in qc_rows if r["pair_status"] in ("MISSING_JPG", "AMBIGUOUS_JPG"))
    n_missing_raw = sum(1 for r in qc_rows if r["pair_status"] == "MISSING_RAW")
    n_missing_dark = sum(1 for r in qc_rows if str(r["dark_match_status"]).startswith("MISSING_DARK"))
    n_missing_roi = sum(1 for r in qc_rows if "MISSING_ROI" in str(r["warnings"]))
    over80_rows = [r for r in qc_rows if r["is_over80"] == "YES"]
    measured_white = [r for r in qc_rows if r["white_over80_max_pct"] != ""]

    max_dn_sources = sorted({f"{r['max_dn_used']} ({r['max_dn_source']})" for r in qc_rows if r["max_dn_used"] != ""})
    iso_values = sorted({str(r["exif_iso"]) for r in qc_rows if r["exif_iso"] != ""})
    exp_values = sorted({str(r["exif_exposure_s"]) for r in qc_rows if r["exif_exposure_s"] != ""})

    lines: list[str] = [
        "# Báo cáo QC nhanh — Lab 4 (Nhóm A)",
        "",
        f"- **Thời điểm chạy:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}",
        f"- **Thư mục ảnh (`--raw-dir`):** `{raw_dir}`",
        f"- **Thư mục dark frame (`--dark-dir`):** `{dark_dir if dark_dir else 'null (chưa cung cấp)'}`",
        f"- **File cấu hình ROI:** `{roi_config_path}`",
        "",
        "## 1. Tóm tắt số lượng lần chụp & toàn vẹn dữ liệu",
        "",
        "> Quy ước: **1 cặp RAW + JPG = 1 lần chụp** (không nhân đôi).",
        "",
        "| Hạng mục | Số lượng |",
        "|---|---:|",
        f"| Tổng số lần chụp phát hiện | {total} |",
        f"| Đủ cặp RAW + JPG | {n_paired} |",
        f"| Thiếu JPG / JPG mơ hồ (có RAW) | {n_missing_jpg} |",
        f"| Thiếu RAW (chỉ có JPG — không đo định lượng) | {n_missing_raw} |",
        f"| Thiếu dark frame tương ứng | {n_missing_dark} |",
        f"| Chưa gán cụm ROI / thiếu hộp ROI | {n_missing_roi} |",
        f"| Số ảnh đã đo tấm trắng | {len(measured_white)} |",
        f"| Số ảnh có tấm trắng vượt ngưỡng {sat_fraction * 100:.0f}% (tỷ lệ > {over80_flag_ratio * 100:.2f}%) | {len(over80_rows)} |",
        f"| Số dòng trong `roi_measurements.csv` (đủ dữ liệu / tổng) | {complete_roi_rows} / {total_roi_rows} |",
        "",
        "## 2. Kết quả kiểm tra cháy sáng tấm trắng (ngưỡng ≥ 80% mức tối đa)",
        "",
    ]

    if not measured_white:
        lines.append("- **Chưa có ảnh nào đo được tấm trắng** (kiểm tra lại file `roi_clusters.json` hoặc đường dẫn RAW).")
    elif not over80_rows:
        max_seen = max(float(r["white_over80_max_pct"]) for r in measured_white)
        lines.append(
            f"- **ĐẠT:** Không có ảnh nào trong {len(measured_white)} ảnh đo được có tỷ lệ pixel tấm trắng "
            f"≥ {sat_fraction * 100:.0f}% vượt quá {over80_flag_ratio * 100:.2f}% "
            f"(mức cao nhất ghi nhận: **{max_seen:.3f}%**)."
        )
    else:
        lines.append(
            f"- **CẢNH BÁO CHÁY SÁNG:** Có **{len(over80_rows)} / {len(measured_white)}** ảnh có pixel tấm trắng "
            f"đạt ngưỡng ≥ {sat_fraction * 100:.0f}% mức tối đa:"
        )
        lines.append("")
        lines.append("| Ảnh (`capture_id`) | Ngày | Phiên | Red ≥80% (%) | Green ≥80% (%) | NIR ≥80% (%) | Max DN (R/G/NIR) | ≥3871 DN (%) |")
        lines.append("|---|---|---|---:|---:|---:|---|---:|")
        for r in over80_rows:
            r_pct = float(r["white_over80_red"]) * 100.0
            g_pct = float(r["white_over80_green"]) * 100.0
            n_pct = float(r["white_over80_nir"]) * 100.0
            max_triplet = f"{r['white_max_red']} / {r['white_max_green']} / {r['white_max_nir']}"
            lines.append(
                f"| `{r['capture_id']}` | {r['date'] or 'null'} | {r['session'] or 'null'} | "
                f"{r_pct:.2f}% | {g_pct:.2f}% | {n_pct:.2f}% | {max_triplet} | {r['white_over_plateau3871_max_pct'] or 'null'}% |"
            )

    lines.extend(["", "## 3. Ảnh thiếu cặp RAW/JPG, thiếu dark frame hoặc có cảnh báo", ""])
    flagged = [r for r in qc_rows if r["warnings"]]
    if not flagged:
        lines.append("- Không có ảnh nào thiếu cặp RAW/JPG, thiếu dark frame hoặc lỗi ROI.")
    else:
        lines.append("| Ảnh (`capture_id`) | Ngày | Phiên | Cặp RAW/JPG | Dark frame | Cảnh báo |")
        lines.append("|---|---|---|---|---|---|")
        for r in flagged:
            lines.append(
                f"| `{r['capture_id']}` | {r['date'] or 'null'} | {r['session'] or 'null'} | "
                f"{r['pair_status']} | {r['dark_match_status']} | `{r['warnings']}` |"
            )

    lines.extend(
        [
            "",
            "## 4. Thông số kỹ thuật & giả định cần xác nhận",
            "",
            f"- **Mức tối đa dùng cho ngưỡng 80% (`max_dn_used`):** {', '.join(max_dn_sources) if max_dn_sources else 'null (chưa xác định)'}.",
            f"  - *Lưu ý từ Lab 2B/Lab 3:* RAW MAPIR Survey3W là 12-bit đóng gói (mức lý thuyết `4095`, 80% = `3276`), nhưng cảm biến thực tế từng quan sát trần bão hòa quanh `{OBSERVED_SURVEY3W_PLATEAU_DN}..{OBSERVED_SURVEY3W_MAX_DN}` DN. Nếu thầy yêu cầu tính 80% theo trần thực tế cảm biến, chạy lại với `--max-dn {OBSERVED_SURVEY3W_MAX_DN}`.",
            f"- **Thứ tự CFA & ánh xạ kênh:** `cfa_pattern={cfa_pattern}`, `band_to_cfa={band_to_cfa}` (không demosaic; Green tính trên toàn bộ pixel G1 + G2 riêng lẻ để không che khuất pixel bão hòa).",
            f"- **Chế độ trừ dark frame:** `{dark_mode}`.",
            f"- **EXIF ISO ghi nhận từ JPG:** {', '.join(iso_values) if iso_values else 'null (không có EXIF)'}.",
            f"- **EXIF tốc độ màn trập (giây) từ JPG:** {', '.join(exp_values) if exp_values else 'null (không có EXIF)'}.",
            "",
            "## 5. Bước tiếp theo (chạy script phân tích Lab 4 hiện có)",
            "",
        ]
    )

    target_csv = complete_csv_path if complete_csv_path is not None else roi_csv_path
    lines.append("```powershell")
    lines.append(f"python BaiLab/Lab4/scripts/analyze_lab4.py --input \"{target_csv}\" --output \"{out_path.parent / 'analysis_output'}\"")
    lines.append("```")
    if complete_csv_path is not None:
        lines.append("")
        lines.append(
            f"> **Lưu ý:** Có {total_roi_rows - complete_roi_rows} dòng thiếu số đo (thiếu RAW/dark frame/ROI) "
            f"được giữ `null` (trống) trong `{roi_csv_path.name}` để không bịa số. "
            f"`{complete_csv_path.name}` chỉ gồm {complete_roi_rows} dòng đầy đủ để chạy thử `analyze_lab4.py`."
        )

    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Nhóm A Lab 4 — Trích xuất số đo ROI từ RAW + dark frame ra roi_measurements.csv & báo cáo QC."
    )
    parser.add_argument("--raw-dir", required=True, type=Path, help="Thư mục chứa ảnh RAW + JPG Lab 4 (vd: ../AgriScan-Data/lab-04/raw)")
    parser.add_argument("--dark-dir", type=Path, default=None, help="Thư mục chứa dark frame (vd: ../AgriScan-Data/lab-04/dark)")
    parser.add_argument("--out-dir", required=True, type=Path, help="Thư mục xuất roi_measurements.csv và báo cáo QC (vd: ../AgriScan-Data/lab-04/logs)")
    parser.add_argument("--roi-config", type=Path, default=None, help="File JSON tọa độ ROI từ roi_picker.py (mặc định: <out-dir>/roi_clusters.json)")
    parser.add_argument("--manifest", type=Path, default=None, help="File CSV manifest tùy chọn để ghi đè date/session/cluster_id/dark_file")
    parser.add_argument("--default-cluster", default=None, help="Tên cụm ROI dùng mặc định cho các ảnh chưa gán tường minh (không đoán tự động nếu bỏ trống)")
    parser.add_argument("--bit-depth", type=int, default=None, help="Ghi đè bit depth thực tế của RAW (vd: 12 -> max_dn=4095). Mặc định lấy từ decoder RAW")
    parser.add_argument("--max-dn", type=float, default=None, help="Ghi đè mức tối đa (DN) để tính ngưỡng 80%% (vd: 4095 hoặc 3947). Ưu tiên cao hơn --bit-depth")
    parser.add_argument("--saturation-fraction", type=float, default=0.80, help="Ngưỡng tỷ lệ mức tối đa (mặc định: 0.80 = 80%%)")
    parser.add_argument("--over80-flag-ratio", type=float, default=0.0, help="Cờ cháy sáng nếu tỷ lệ pixel >=80%% vượt ngưỡng này (mặc định: 0.0, tức có bất kỳ pixel nào >=80%%; vd 0.01 = 1%%)")
    parser.add_argument("--dark-mode", choices=("full_frame", "same_roi"), default="full_frame", help="Cách tính mức nền tối từ dark frame (mặc định: full_frame)")
    parser.add_argument("--allow-shared-dark", action="store_true", help="Cho phép dùng chung dark frame khi ngày/phiên thiếu dark (vẫn gắn cờ cảnh báo SHARED_DARK)")
    parser.add_argument("--max-delta-seconds", type=float, default=3.0, help="Độ lệch tối đa (giây) khi ghép cặp RAW+JPG kiểu Survey3")
    parser.add_argument("--limit", type=int, default=None, help="Chỉ chạy thử trên N lần chụp đầu tiên (vd: --limit 5)")
    parser.add_argument("--save-overlays", action="store_true", help="Lưu ảnh PNG vẽ chồng khung ROI lên từng ảnh để kiểm tra lệch góc chụp tay")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    args.out_dir.mkdir(parents=True, exist_ok=True)
    roi_config_path = args.roi_config or (args.out_dir / "roi_clusters.json")
    if not roi_config_path.exists():
        raise FileNotFoundError(
            f"Không tìm thấy file cấu hình ROI: {roi_config_path}. "
            f"Hãy chạy roi_picker.py trước để tạo roi_clusters.json."
        )

    cfg = json.loads(roi_config_path.read_text(encoding="utf-8"))
    cfg_camera = cfg.get("camera", {})
    clusters: dict[str, dict[str, Any]] = cfg.get("clusters", {})

    cfa_pattern = str(cfg_camera.get("cfa_pattern") or DEFAULT_CFA_PATTERN)
    band_to_cfa = dict(cfg_camera.get("band_to_cfa") or DEFAULT_BAND_TO_CFA)
    raw_width = int(cfg_camera.get("raw_width") or 4000)
    raw_height = int(cfg_camera.get("raw_height") or 3000)
    sat_fraction = float(args.saturation_fraction)

    captures = discover_captures(args.raw_dir, max_delta_seconds=args.max_delta_seconds)
    overrides = load_manifest_overrides(args.manifest)
    captures = apply_manifest_overrides(captures, overrides)
    if args.limit is not None:
        captures = captures[: args.limit]

    dark_records = discover_dark_frames(args.dark_dir, max_delta_seconds=args.max_delta_seconds)

    dark_full_cache: dict[Path, dict[str, float]] = {}
    dark_mosaic_cache: dict[Path, np.ndarray] = {}

    roi_rows: list[dict[str, Any]] = []
    complete_rows: list[dict[str, Any]] = []
    qc_rows: list[dict[str, Any]] = []

    for cap in captures:
        ov = overrides.get(cap.capture_id)
        if ov is None and cap.raw_path is not None:
            ov = overrides.get(cap.raw_path.name) or overrides.get(cap.raw_path.stem)

        warnings = list(cap.warnings)
        if cap.date is None:
            warnings.append("MISSING_DATE")
        if cap.session is None:
            warnings.append("MISSING_SESSION")

        cid, cluster, cluster_src = _resolve_cluster(
            cap,
            clusters,
            manifest_override=ov,
            default_cluster=args.default_cluster,
        )
        if cluster is None:
            warnings.append(f"MISSING_ROI_CLUSTER({cluster_src})")

        explicit_dark = ov.get("dark_file") if ov else None
        dark_status, dark_paths = match_dark_frames(
            cap,
            dark_records,
            dark_dir=args.dark_dir,
            explicit_dark_file=explicit_dark or None,
            allow_shared_dark=args.allow_shared_dark,
        )
        if dark_status.startswith("MISSING_DARK"):
            warnings.append(dark_status)
        elif dark_status == "shared_dark_fallback":
            warnings.append("SHARED_DARK_USED")

        # Initialize per-capture metrics as None (null — never fabricate!)
        bit_depth: int | None = None
        max_dn: float | None = None
        max_dn_src = ""
        threshold_80: float | None = None
        white_means: dict[str, float | None] = {"red": None, "green": None, "nir": None}
        white_maxes: dict[str, float | None] = {"red": None, "green": None, "nir": None}
        white_over80: dict[str, float | None] = {"red": None, "green": None, "nir": None}
        white_over_plateau_pct: float | None = None
        white_n_red: int | None = None
        dark_means: dict[str, float | None] = {"red": None, "green": None, "nir": None}
        is_over80_str = ""

        mosaic: np.ndarray | None = None
        raw_meta: dict[str, Any] = {}
        if cap.raw_path is not None and cap.raw_path.exists():
            try:
                mosaic, raw_meta = decode_raw_checked(
                    cap.raw_path, width=raw_width, height=raw_height
                )
                bit_depth, max_dn, max_dn_src = _resolve_max_dn(
                    raw_meta,
                    cfg_camera,
                    cli_bit_depth=args.bit_depth,
                    cli_max_dn=args.max_dn,
                )
                if max_dn is not None:
                    threshold_80 = sat_fraction * max_dn
                else:
                    warnings.append("MISSING_MAX_DN")
            except Exception as exc:
                warnings.append(f"RAW_DECODE_ERROR:{exc}")
                mosaic = None

        white_boxes = list(cluster.get("white_target") or []) if cluster else []
        units = list(cluster.get("units") or []) if cluster else []

        # Compute dark means if dark RAW exists
        if dark_paths:
            try:
                if args.dark_mode == "same_roi" and not white_boxes:
                    warnings.append("MISSING_ROI_FOR_DARK_SAME_ROI")
                else:
                    dm = _compute_dark_means(
                        dark_paths,
                        dark_mode=args.dark_mode,
                        white_boxes=white_boxes,
                        raw_width=raw_width,
                        raw_height=raw_height,
                        cfa_pattern=cfa_pattern,
                        band_to_cfa=band_to_cfa,
                        full_cache=dark_full_cache,
                        mosaic_cache=dark_mosaic_cache,
                    )
                    dark_means = {"red": dm["red"], "green": dm["green"], "nir": dm["nir"]}
            except Exception as exc:
                warnings.append(f"DARK_DECODE_ERROR:{exc}")

        # Measure white_target ROI on RAW
        if mosaic is not None and cluster is not None:
            if not white_boxes:
                warnings.append("MISSING_ROI_WHITE_TARGET")
            else:
                try:
                    wpix = extract_roi_cfa_pixels(
                        mosaic, white_boxes, cfa_pattern=cfa_pattern, band_to_cfa=band_to_cfa
                    )
                    white_n_red = int(wpix["red"].size)
                    for b in ("red", "green", "nir"):
                        arr = wpix[b].astype(np.float64)
                        if arr.size == 0:
                            raise ValueError(f"ROI tấm trắng không có pixel ở kênh {b}")
                        white_means[b] = float(arr.mean())
                        white_maxes[b] = float(arr.max())
                        if threshold_80 is not None:
                            white_over80[b] = float(np.mean(arr >= threshold_80))

                    if all(v is not None for v in white_over80.values()):
                        max_ratio = max(float(v) for v in white_over80.values() if v is not None)
                        is_over80_str = "YES" if max_ratio > args.over80_flag_ratio else "NO"
                        if is_over80_str == "YES":
                            warnings.append(f"WHITE_OVER80({max_ratio * 100:.2f}%)")

                    if bit_depth == 12:
                        plateau_ratios = [
                            float(np.mean(wpix[b] >= OBSERVED_SURVEY3W_PLATEAU_DN))
                            for b in ("red", "green", "nir")
                        ]
                        white_over_plateau_pct = max(plateau_ratios) * 100.0

                    # Check white_mean - dark_mean > 0 (required by analyze_lab4.py)
                    if (
                        dark_means["red"] is not None
                        and dark_means["nir"] is not None
                        and white_means["red"] is not None
                        and white_means["nir"] is not None
                    ):
                        if (white_means["red"] - dark_means["red"]) <= 0 or (
                            white_means["nir"] - dark_means["nir"]
                        ) <= 0:
                            warnings.append("INVALID_WHITE_MINUS_DARK_LE_0")
                except Exception as exc:
                    warnings.append(f"WHITE_ROI_ERROR:{exc}")

            if args.save_overlays and (white_boxes or units):
                wl_prev = float(raw_meta.get("white_level") or 4095.0)
                pv = build_raw_preview(mosaic, white_level=wl_prev)
                save_roi_overlay(
                    pv,
                    (int(mosaic.shape[0]), int(mosaic.shape[1])),
                    white_boxes,
                    units,
                    args.out_dir / "roi_overlays" / f"{cap.capture_id}.png",
                    title=f"{cap.capture_id} | cluster={cid} | over80={is_over80_str}",
                )

        # Measure each plant unit ROI -> emit 1 row per (capture, unit_id) in roi_measurements.csv
        if cluster is not None and units:
            for unit in units:
                uid = str(unit["unit_id"])
                group = str(unit["group"])
                uboxes = list(unit.get("boxes") or [])
                plant_red: float | None = None
                plant_nir: float | None = None

                if mosaic is not None:
                    if not uboxes:
                        warnings.append(f"MISSING_ROI_UNIT:{uid}")
                    else:
                        try:
                            upix = extract_roi_cfa_pixels(
                                mosaic, uboxes, cfa_pattern=cfa_pattern, band_to_cfa=band_to_cfa
                            )
                            plant_red = float(upix["red"].astype(np.float64).mean())
                            plant_nir = float(upix["nir"].astype(np.float64).mean())
                        except Exception as exc:
                            warnings.append(f"UNIT_ROI_ERROR:{uid}:{exc}")

                row = {
                    "image": cap.capture_id,
                    "date": cap.date or "",
                    "session": cap.session or "",
                    "unit_id": uid,
                    "group": group,
                    "plant_red_mean": _fmt(plant_red, 4),
                    "plant_nir_mean": _fmt(plant_nir, 4),
                    "white_red_mean": _fmt(white_means["red"], 4),
                    "white_nir_mean": _fmt(white_means["nir"], 4),
                    "dark_red_mean": _fmt(dark_means["red"], 4),
                    "dark_nir_mean": _fmt(dark_means["nir"], 4),
                    "white_over80_red": _fmt(white_over80["red"], 6),
                    "white_over80_green": _fmt(white_over80["green"], 6),
                    "white_over80_nir": _fmt(white_over80["nir"], 6),
                }
                roi_rows.append(row)
                if all(row[col] != "" for col in ROI_CSV_COLUMNS):
                    complete_rows.append(row)

        over80_vals = [v for v in white_over80.values() if v is not None]
        max_over80_pct = (max(over80_vals) * 100.0) if over80_vals else None
        dedup_warnings = list(dict.fromkeys(warnings))
        qc_status = "PASS" if not dedup_warnings else "WARNING"

        qc_rows.append(
            {
                "capture_id": cap.capture_id,
                "raw_file": cap.raw_path.name if cap.raw_path else "",
                "jpg_file": cap.jpg_path.name if cap.jpg_path else "",
                "pair_status": cap.pair_status,
                "date": cap.date or "",
                "date_source": cap.date_source,
                "session": cap.session or "",
                "session_source": cap.session_source,
                "cluster_id": cid or "",
                "cluster_match_source": cluster_src,
                "dark_file": ";".join(p.name for p in dark_paths),
                "dark_match_status": dark_status,
                "bit_depth": "" if bit_depth is None else str(bit_depth),
                "max_dn_used": _fmt(max_dn, 2),
                "max_dn_source": max_dn_src,
                "threshold_80_dn": _fmt(threshold_80, 2),
                "white_pixel_count_red": "" if white_n_red is None else str(white_n_red),
                "white_red_mean": _fmt(white_means["red"], 4),
                "white_green_mean": _fmt(white_means["green"], 4),
                "white_nir_mean": _fmt(white_means["nir"], 4),
                "white_max_red": _fmt(white_maxes["red"], 1),
                "white_max_green": _fmt(white_maxes["green"], 1),
                "white_max_nir": _fmt(white_maxes["nir"], 1),
                "white_over80_red": _fmt(white_over80["red"], 6),
                "white_over80_green": _fmt(white_over80["green"], 6),
                "white_over80_nir": _fmt(white_over80["nir"], 6),
                "white_over80_max_pct": _fmt(max_over80_pct, 3),
                "white_over_plateau3871_max_pct": _fmt(white_over_plateau_pct, 3),
                "is_over80": is_over80_str,
                "dark_red_mean": _fmt(dark_means["red"], 4),
                "dark_nir_mean": _fmt(dark_means["nir"], 4),
                "exif_iso": "" if cap.exif_iso is None else str(cap.exif_iso),
                "exif_exposure_s": _fmt(cap.exif_exposure_s, 6),
                "exif_model": cap.exif_model or "",
                "qc_status": qc_status,
                "warnings": "; ".join(dedup_warnings),
            }
        )

    # Write roi_measurements.csv
    roi_csv_path = args.out_dir / "roi_measurements.csv"
    with roi_csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=ROI_CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(roi_rows)

    complete_csv_path: Path | None = None
    if len(complete_rows) < len(roi_rows):
        complete_csv_path = args.out_dir / "roi_measurements_complete.csv"
        with complete_csv_path.open("w", encoding="utf-8", newline="") as f:
            writer = csv.DictWriter(f, fieldnames=ROI_CSV_COLUMNS)
            writer.writeheader()
            writer.writerows(complete_rows)

    # Write qc_by_capture.csv
    qc_csv_path = args.out_dir / "qc_by_capture.csv"
    with qc_csv_path.open("w", encoding="utf-8", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=QC_CSV_COLUMNS)
        writer.writeheader()
        writer.writerows(qc_rows)

    # Write qc_summary.md
    qc_md_path = args.out_dir / "qc_summary.md"
    _write_qc_markdown(
        qc_md_path,
        raw_dir=args.raw_dir,
        dark_dir=args.dark_dir,
        roi_config_path=roi_config_path,
        qc_rows=qc_rows,
        total_roi_rows=len(roi_rows),
        complete_roi_rows=len(complete_rows),
        over80_flag_ratio=args.over80_flag_ratio,
        sat_fraction=sat_fraction,
        cfa_pattern=cfa_pattern,
        band_to_cfa=band_to_cfa,
        dark_mode=args.dark_mode,
        roi_csv_path=roi_csv_path,
        complete_csv_path=complete_csv_path,
    )

    n_over80 = sum(1 for r in qc_rows if r["is_over80"] == "YES")
    print(f"Hoàn tất xử lý {len(qc_rows)} lần chụp (xuất {len(roi_rows)} dòng ROI, đủ dữ liệu: {len(complete_rows)}).")
    print(f"  - Ảnh có tấm trắng cháy sáng (≥ {sat_fraction * 100:.0f}%): {n_over80}")
    print(f"  - ROI CSV:    {roi_csv_path.resolve()}")
    if complete_csv_path is not None:
        print(f"  - Complete:   {complete_csv_path.resolve()} (chỉ các dòng không có giá trị trống)")
    print(f"  - QC CSV:     {qc_csv_path.resolve()}")
    print(f"  - QC Summary: {qc_md_path.resolve()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
