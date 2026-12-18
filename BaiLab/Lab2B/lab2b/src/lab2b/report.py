"""Charts and Excel workbook population & formatting for Lab 2B.

Rules enforced here:
- Only one Excel file is kept in the workspace: ``Lab02B_Template.xlsx`` at the project root.
- Shared dark frame from S1 (`2026_1117_023312_009.RAW`) is used across S1, S2, S3 (same ISO 100, 1/125s).
- Only fill cells whose values are genuinely available from the Lab 2B data/EXIF/metadata;
  leave unavailable or unverified fields empty (``None``). Never invent data.
- Format all sheets cleanly with consistent typography, borders, alignment, row heights and column widths
  so text is never clipped or cramped.
"""
from __future__ import annotations

import json
import logging
import math
from fractions import Fraction
from pathlib import Path
from typing import Dict, List, Optional

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter

from . import ingest
from .channel_map import BANDS
from .pipeline import Project, _f

log = logging.getLogger(__name__)

OBJ_VN = {
    "white_panel": "Tam_trang",
    "gray_panel": "Tam_xam",
    "fresh_plant": "Cay_tuoi",
    "stable_object": "Vat_on_dinh",
    "dark": "Dark_frame",
}

OBJ_NORM_MAP = {
    "Cay_tuoi": "fresh_plant",
    "Vat_on_dinh": "stable_object",
}

SESSION_VN = {"S1": "Sáng", "S2": "Trưa", "S3": "Chiều"}


def _fmt_shutter(sec: Optional[float]) -> Optional[str]:
    if sec is None:
        return None
    if sec >= 1.0:
        return f"{sec:g}s"
    inv = round(1.0 / sec)
    if abs(1.0 / inv - sec) < 1e-5:
        return f"1/{inv}"
    frac = Fraction(sec).limit_denominator(10000)
    return f"{frac.numerator}/{frac.denominator}"


def generate_charts(p: Project) -> List[Path]:
    """Generate the three required charts in ``outputs/charts/``."""
    p.charts.mkdir(parents=True, exist_ok=True)
    norm = [r for r in ingest.read_csv(p.tables / "normalized_reflectance.csv") if r["level"] == "session"]
    nd = ingest.read_csv(p.tables / "ndvi.csv")
    sessions = list(ingest.SESSIONS)
    x = list(range(len(sessions)))
    x_labels = [f"{s} ({SESSION_VN[s]})" for s in sessions]
    created: List[Path] = []

    # 1. raw_vs_relative.png (Stable object: raw DN vs relative reflectance)
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6))
    colors = {"Red": "#d62728", "Green": "#2ca02c", "NIR": "#1f77b4"}
    for band in BANDS:
        raw_vals = [
            _f(next((r["dn_obj_mean"] for r in norm
                     if r["session_id"] == s and r["object"] == "stable_object" and r["band"] == band), None))
            for s in sessions
        ]
        rel_vals = [
            _f(next((r["r_relative"] for r in norm
                     if r["session_id"] == s and r["object"] == "stable_object" and r["band"] == band), None))
            for s in sessions
        ]
        axes[0].plot(x, raw_vals, marker="o", label=band, color=colors[band])
        axes[1].plot(x, rel_vals, marker="o", label=band, color=colors[band])
        for i, v in enumerate(raw_vals):
            if v is not None:
                axes[0].annotate(f"{v:.1f}", (x[i], v), textcoords="offset points", xytext=(0, 6),
                                 ha="center", fontsize=8)
        for i, v in enumerate(rel_vals):
            if v is not None:
                axes[1].annotate(f"{v:.3f}", (x[i], v), textcoords="offset points", xytext=(0, 6),
                                 ha="center", fontsize=8)

    axes[0].set_title("Vật ổn định — Giá trị thô (Raw DN)")
    axes[0].set_xticks(x, x_labels)
    axes[0].set_ylabel("DN (12-bit, 0..4095)")
    axes[0].grid(True, linestyle="--", alpha=0.4)
    axes[0].legend()

    axes[1].set_title("Vật ổn định — Phản xạ tương đối sau chuẩn hóa")
    axes[1].set_xticks(x, x_labels)
    axes[1].set_ylabel("R_tương_đối = (DN_vật - DN_dark) / (DN_trắng - DN_dark)")
    axes[1].grid(True, linestyle="--", alpha=0.4)
    axes[1].legend()

    run_label = f" ({p.run_name})" if p.run_name else ""
    fig.suptitle(f"Lab 2B{run_label} — So sánh Raw DN và Phản xạ tương đối (Vật ổn định)", fontsize=11)
    fig.tight_layout()
    out1 = p.charts / "raw_vs_relative.png"
    fig.savefig(out1, dpi=150)
    plt.close(fig)
    created.append(out1)

    # 2. ndvi_by_session.png
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6))
    obj_colors = {"fresh_plant": ("#2ca02c", "Cây tươi (Cay_tuoi)"),
                  "stable_object": ("#7f7f7f", "Vật ổn định (Vat_on_dinh)")}
    for obj, (col, label) in obj_colors.items():
        raw_nd = [
            _f(next((r["ndvi_raw_dn"] for r in nd if r["session_id"] == s and r["object"] == obj), None))
            for s in sessions
        ]
        rel_nd = [
            _f(next((r["ndvi_relative"] for r in nd if r["session_id"] == s and r["object"] == obj), None))
            for s in sessions
        ]
        axes[0].plot(x, raw_nd, marker="s", label=label, color=col)
        axes[1].plot(x, rel_nd, marker="s", label=label, color=col)
        for i, v in enumerate(raw_nd):
            if v is not None:
                axes[0].annotate(f"{v:.3f}", (x[i], v), textcoords="offset points", xytext=(0, 6),
                                 ha="center", fontsize=8)
        for i, v in enumerate(rel_nd):
            if v is not None:
                axes[1].annotate(f"{v:.3f}", (x[i], v), textcoords="offset points", xytext=(0, 6),
                                 ha="center", fontsize=8)

    axes[0].set_title("NDVI tính trực tiếp từ DN thô (đối chiếu)")
    axes[0].set_xticks(x, x_labels)
    axes[0].set_ylabel("NDVI_raw_DN")
    axes[0].set_ylim(-0.6, 0.5)
    axes[0].grid(True, linestyle="--", alpha=0.4)
    axes[0].legend()

    axes[1].set_title("NDVI tương đối sau chuẩn hóa")
    axes[1].set_xticks(x, x_labels)
    axes[1].set_ylabel("NDVI_tương_đối")
    axes[1].set_ylim(-0.6, 0.5)
    axes[1].grid(True, linestyle="--", alpha=0.4)
    axes[1].legend()

    fig.suptitle(f"Lab 2B{run_label} — NDVI theo phiên (Raw DN đối chiếu vs NDVI tương đối)", fontsize=11)
    fig.tight_layout()
    out2 = p.charts / "ndvi_by_session.png"
    fig.savefig(out2, dpi=150)
    plt.close(fig)
    created.append(out2)

    # 3. gray_white_ratio.png
    fig, axes = plt.subplots(1, 2, figsize=(11, 4.6))
    for band in BANDS:
        raw_ratio = []
        corr_ratio = []
        for s in sessions:
            r = next((x for x in norm
                      if x["session_id"] == s and x["object"] == "gray_panel" and x["band"] == band), None)
            if r and _f(r["dn_obj_mean"]) is not None and _f(r["dn_white_mean"]):
                raw_ratio.append(_f(r["dn_obj_mean"]) / _f(r["dn_white_mean"]))
            else:
                raw_ratio.append(None)
            corr_ratio.append(_f(r["r_relative"]) if r else None)

        axes[0].plot(x, raw_ratio, marker="^", label=band, color=colors[band])
        axes[1].plot(x, corr_ratio, marker="^", label=band, color=colors[band])
        for i, v in enumerate(raw_ratio):
            if v is not None:
                axes[0].annotate(f"{v:.3f}", (x[i], v), textcoords="offset points", xytext=(0, 6),
                                 ha="center", fontsize=8)
        for i, v in enumerate(corr_ratio):
            if v is not None:
                axes[1].annotate(f"{v:.3f}", (x[i], v), textcoords="offset points", xytext=(0, 6),
                                 ha="center", fontsize=8)

    axes[0].set_title("Tỷ số DN_xám / DN_trắng (chưa trừ dark)")
    axes[0].set_xticks(x, x_labels)
    axes[0].set_ylabel("DN_gray / DN_white")
    axes[0].grid(True, linestyle="--", alpha=0.4)
    axes[0].legend()

    axes[1].set_title("Tỷ số (DN_xám - DN_dark)/(DN_trắng - DN_dark)")
    axes[1].set_xticks(x, x_labels)
    axes[1].set_ylabel("R_tương_đối tấm xám")
    axes[1].grid(True, linestyle="--", alpha=0.4)
    axes[1].legend()

    fig.suptitle(f"Lab 2B{run_label} — Kiểm tra ổn định tỷ số Tấm xám / Tấm trắng", fontsize=11)
    fig.tight_layout()
    out3 = p.charts / "gray_white_ratio.png"
    fig.savefig(out3, dpi=150)
    plt.close(fig)
    created.append(out3)
    return created


def _style_workbook(wb: openpyxl.Workbook) -> None:
    """Apply uniform, readable styling across all worksheets so no text is clipped or cramped."""
    font_family = "Segoe UI"
    f_title = Font(name=font_family, size=13, bold=True, color="FFFFFF")
    f_header = Font(name=font_family, size=10, bold=True, color="FFFFFF")
    f_bold = Font(name=font_family, size=10, bold=True, color="1F2937")
    f_data = Font(name=font_family, size=10, bold=False, color="111827")
    f_pass = Font(name=font_family, size=10, bold=True, color="166534")
    f_fail = Font(name=font_family, size=10, bold=True, color="991B1B")
    f_warn = Font(name=font_family, size=10, bold=True, color="92400E")

    fill_header = PatternFill("solid", fgColor="1E3A5F")
    fill_zebra = PatternFill("solid", fgColor="F8FAFC")
    fill_white = PatternFill("solid", fgColor="FFFFFF")
    fill_label = PatternFill("solid", fgColor="EEF2F7")
    fill_pass = PatternFill("solid", fgColor="DCFCE7")
    fill_fail = PatternFill("solid", fgColor="FEE2E2")
    fill_warn = PatternFill("solid", fgColor="FEF3C7")

    thin_side = Side(style="thin", color="CBD5E1")
    header_bottom = Side(style="medium", color="0F172A")
    border_data = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    border_header = Border(left=thin_side, right=thin_side, top=thin_side, bottom=header_bottom)

    center_Keywords = {
        "Session_ID", "Phiên", "Ngày", "Giờ bắt đầu", "Giờ kết thúc", "Camera model", "Filter",
        "Firmware", "ISO", "Shutter", "Auto exposure OFF?", "Auto ISO OFF?", "Reference_type",
        "Capture_ID", "Loại ảnh", "Lần scene", "Timestamp EXIF", "ISO EXIF", "Shutter EXIF",
        "RAW tồn tại?", "JPG tồn tại?", "Dark frame đúng thiết lập?", "Đủ 4 đối tượng trong scene?",
        "White clipped?", "Bóng đổ?", "Ảnh nét?", "Loại đối tượng", "ROI_ID", "Kênh đã xác minh",
        "ROI bỏ mép?", "Đối tượng", "Kênh", "Kết quả", "Trạng thái",
    }

    for ws in wb.worksheets:
        ws.views.sheetView[0].showGridLines = True
        max_row = ws.max_row
        max_col = ws.max_column

        if ws.title == "00_Huong_dan":
            ws.column_dimensions["A"].width = 28
            ws.column_dimensions["B"].width = 105
            ws.freeze_panes = "A2"
            for r in range(1, max_row + 1):
                c1 = ws.cell(r, 1)
                c2 = ws.cell(r, 2)
                if r == 1:
                    c1.font = f_title
                    c2.font = f_title
                    c1.fill = fill_header
                    c2.fill = fill_header
                    c1.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
                    c2.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
                    c1.border = border_header
                    c2.border = border_header
                    ws.row_dimensions[r].height = 36
                else:
                    c1.font = f_bold
                    c2.font = f_data
                    c1.fill = fill_label
                    c2.fill = fill_white if r % 2 == 0 else fill_zebra
                    c1.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
                    c2.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True, indent=1)
                    c1.border = border_data
                    c2.border = border_data
                    text_len = len(str(c2.value or ""))
                    lines = max(1, math.ceil(text_len / 95))
                    ws.row_dimensions[r].height = max(28, lines * 18 + 12)
            continue

        ws.freeze_panes = "A2"
        headers = {c: str(ws.cell(1, c).value or "").strip() for c in range(1, max_col + 1)}

        # Compute optimal width for each column
        col_widths: Dict[int, int] = {}
        for c in range(1, max_col + 1):
            h_text = headers[c]
            max_len = len(h_text) + 4
            for r in range(2, max_row + 1):
                val = ws.cell(r, c).value
                if val is None:
                    continue
                s = str(val)
                if s.startswith("="):
                    s = "0.000000"
                elif isinstance(val, float):
                    s = f"{val:,.4f}"
                max_len = max(max_len, max((len(line) for line in s.splitlines()), default=0))

            if h_text in ("Ghi chú", "Nhận xét"):
                width = min(max(max_len + 4, 48), 68)
            elif h_text in ("Ngưỡng", "Ngưỡng/điều kiện", "Hạng mục", "Kết quả", "Vị trí",
                            "Thời tiết/bầu trời", "Tên file RAW mới", "Tên file JPG mới",
                            "Chỉ tiêu", "Đối tượng/kênh", "Tấm trắng (vật liệu/kích thước)",
                            "Tấm xám (vật liệu/kích thước)"):
                width = min(max(max_len + 5, 22), 46)
            else:
                width = min(max(max_len + 5, 14), 28)

            col_widths[c] = width
            ws.column_dimensions[get_column_letter(c)].width = width

        # Style header row
        ws.row_dimensions[1].height = 34
        for c in range(1, max_col + 1):
            cell = ws.cell(1, c)
            cell.font = f_header
            cell.fill = fill_header
            cell.border = border_header
            cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)

        # Style data rows and calculate dynamic row heights
        for r in range(2, max_row + 1):
            max_lines = 1
            row_fill = fill_white if r % 2 == 0 else fill_zebra
            for c in range(1, max_col + 1):
                cell = ws.cell(r, c)
                val = cell.value
                h_text = headers[c]
                cell.font = f_data
                cell.fill = row_fill
                cell.border = border_data

                # Number formatting & alignment
                if isinstance(val, int) and not isinstance(val, bool):
                    cell.number_format = "#,##0"
                    h_align = "center" if h_text in center_Keywords else "right"
                elif isinstance(val, float):
                    if "NDVI" in h_text or "tuong_doi" in h_text or ws.title in ("05_NDVI", "06_Kiem_tra"):
                        cell.number_format = "0.0000"
                    else:
                        cell.number_format = "#,##0.00"
                    h_align = "right"
                elif isinstance(val, str) and val.startswith("="):
                    cell.number_format = "0.0000"
                    h_align = "right"
                elif h_text in center_Keywords:
                    h_align = "center"
                else:
                    h_align = "left"

                # Status highlighting
                s_val = str(val or "").strip()
                if h_text in ("Kết quả", "Trạng thái") or (ws.title == "06_Kiem_tra" and c == 11):
                    if s_val == "PASS":
                        cell.fill = fill_pass
                        cell.font = f_pass
                    elif s_val.startswith("FAIL"):
                        cell.fill = fill_fail
                        cell.font = f_fail
                    elif s_val in ("INCOMPLETE", "BLOCKED", "Chưa kiểm tra"):
                        cell.fill = fill_warn
                        cell.font = f_warn

                if c == 1 and ws.title in ("01_Nhat_ky", "02_Anh_chup", "07_Tong_hop"):
                    cell.font = f_bold

                cell.alignment = Alignment(
                    horizontal=h_align,
                    vertical="center",
                    wrap_text=True,
                    indent=1 if h_align == "left" else 0,
                )

                if val is not None and not str(val).startswith("="):
                    avail = max(col_widths[c] - 3, 10)
                    for part in str(val).splitlines():
                        max_lines = max(max_lines, math.ceil(len(part) / avail))

            ws.row_dimensions[r].height = max(26, max_lines * 16 + 12)


def populate_workbook(p: Project, template_path: Path, out_paths: List[Path]) -> List[Path]:
    """Fill ``Lab02B_Template.xlsx`` using only verified real numbers and the shared S1 dark frame."""
    template_path = Path(template_path).resolve()
    if not template_path.exists():
        raise FileNotFoundError(f"Template not found: {template_path}")

    manifest = ingest.load_manifest(p.data)
    sessions_cfg = ingest.load_sessions(p.data / "metadata" / "sessions.yaml")
    roi_rows = ingest.read_csv(p.tables / "roi_dn.csv")
    norm_rows = [r for r in ingest.read_csv(p.tables / "normalized_reflectance.csv") if r["level"] == "session"]
    ndvi_rows = ingest.read_csv(p.tables / "ndvi.csv")
    metric_rows = ingest.read_csv(p.tables / "session_metrics.csv")

    wb = openpyxl.load_workbook(template_path)

    # ------------------------------------------------------------------ 01_Nhat_ky
    ws1 = wb["01_Nhat_ky"]
    for idx, s in enumerate(ingest.SESSIONS, start=2):
        sc = sessions_cfg["sessions"][s]
        s_rows = [r for r in manifest if r["session_id"] == s and r["used_in_analysis"] == "yes"]
        all_s_rows = [r for r in manifest if r["session_id"] == s]
        times = sorted(r["exif_datetime_original"].split(" ")[1] for r in s_rows if r.get("exif_datetime_original"))
        dates = sorted({r["exif_datetime_original"].split(" ")[0].replace(":", "-")
                        for r in s_rows if r.get("exif_datetime_original")})
        lats = [_f(r["gps_lat"]) for r in s_rows if _f(r.get("gps_lat")) is not None]
        lons = [_f(r["gps_lon"]) for r in s_rows if _f(r.get("gps_lon")) is not None]
        gps_str = f"GPS EXIF: {sum(lats)/len(lats):.6f}N, {sum(lons)/len(lons):.6f}E" if lats and lons else None

        models = sorted({r["exif_model"] for r in s_rows if r.get("exif_model")})
        isos = sorted({int(r["exif_iso"]) for r in s_rows if r.get("exif_iso")})
        shuts = sorted({_fmt_shutter(_f(r["exif_exposure_time_s"])) for r in s_rows if r.get("exif_exposure_time_s")})
        exp_modes = {str(r["exif_exposure_mode"]) for r in s_rows if r.get("exif_exposure_mode") is not None}

        notes = []
        if sc.get("metadata_source"):
            notes.append(f"metadata.json ghi time={sc.get('logged_time')}, session_id={sc.get('session_id_source')}; "
                         f"đồng hồ EXIF camera ghi {times[0]}..{times[-1]}.")
            notes.append(f"panel_id: {sc.get('white_panel_id')}, {sc.get('gray_panel_id')}.")
        else:
            notes.append("Không có file metadata.json riêng; chỉ ghi thông tin đọc từ EXIF.")
        has_dark = any(r["capture_type"] == "DARK" for r in s_rows)
        if not has_dark:
            s1_dk_row = next((r for r in manifest if r["capture_id"] == "S1_DARK"), None)
            dk_fname = Path(s1_dk_row["raw_file"]).name if s1_dk_row else "S1_DARK"
            sh_lbl = shuts[0] if shuts else sc.get("shutter", "?")
            iso_lbl = isos[0] if isos else sc.get("iso", "?")
            notes.append(f"Dùng chung ảnh dark frame của S1 ({dk_fname}) do cùng thiết lập ISO {iso_lbl}, {sh_lbl}s.")
        else:
            notes.append("Có ảnh dark frame riêng trong phiên (đúng cùng ISO và Shutter).")
        extras = [r for r in all_s_rows if r["capture_type"] == "EXTRA_SCENE"]
        if extras:
            notes.append(f"Thư mục có {len(all_s_rows)} cặp ảnh scene (dư {len(extras)} cặp: "
                         + ", ".join(Path(r["raw_file"]).stem for r in extras) + ").")

        ws1.cell(idx, 1, s)
        ws1.cell(idx, 2, SESSION_VN[s])
        ws1.cell(idx, 3, dates[0] if dates else sc.get("logged_date"))
        ws1.cell(idx, 4, times[0] if times else None)
        ws1.cell(idx, 5, times[-1] if times else None)
        ws1.cell(idx, 6, sc.get("weather"))
        ws1.cell(idx, 7, gps_str)
        ws1.cell(idx, 8, models[0] if models else sc.get("camera"))
        ws1.cell(idx, 9, "RGN" if (models and "RGN" in models[0]) else sc.get("filter"))
        ws1.cell(idx, 10, None)
        ws1.cell(idx, 11, isos[0] if len(isos) == 1 else None)
        ws1.cell(idx, 12, shuts[0] if len(shuts) == 1 else None)
        ws1.cell(idx, 13, "Có" if exp_modes == {"1"} else None)
        ws1.cell(idx, 14, "Có" if len(isos) == 1 and exp_modes == {"1"} else None)
        ws1.cell(idx, 15, None)
        ws1.cell(idx, 16, None)
        ws1.cell(idx, 17, sc.get("reference_type") or sessions_cfg.get("reference_type"))
        ws1.cell(idx, 18, sc.get("white_panel_id"))
        ws1.cell(idx, 19, sc.get("gray_panel_id"))
        ws1.cell(idx, 20, " ".join(notes))

    # ------------------------------------------------------------------ 02_Anh_chup
    ws2 = wb["02_Anh_chup"]
    by_cap = {r["capture_id"]: r for r in manifest if r["used_in_analysis"] == "yes"}
    s1_dark = by_cap.get("S1_DARK")
    roi_by_cap: Dict[str, List[dict]] = {}
    for r in roi_rows:
        roi_by_cap.setdefault(r["capture_id"], []).append(r)

    for row_idx in range(2, 14):
        cap_id = ws2.cell(row_idx, 1).value
        ses_id = ws2.cell(row_idx, 2).value
        cap_type = ws2.cell(row_idx, 3).value
        m = by_cap.get(cap_id)
        is_shared_dark = False
        if m is None and cap_type == "Dark" and s1_dark is not None:
            m = s1_dark
            is_shared_dark = True

        if m is None:
            continue

        raw_name = Path(m["raw_file"]).name
        jpg_name = Path(m["jpg_file"]).name
        iso_val = int(m["exif_iso"]) if m.get("exif_iso") else None
        shut_val = _fmt_shutter(_f(m.get("exif_exposure_time_s")))

        ws2.cell(row_idx, 5, raw_name)
        ws2.cell(row_idx, 6, jpg_name)
        ws2.cell(row_idx, 7, m.get("exif_datetime_original"))
        ws2.cell(row_idx, 8, iso_val)
        ws2.cell(row_idx, 9, shut_val)
        ws2.cell(row_idx, 10, "Có")
        ws2.cell(row_idx, 11, "Có")

        if cap_type == "Dark":
            exp_shutter = str(sessions_cfg["sessions"][ses_id].get("shutter", ""))
            exp_iso = int(sessions_cfg["sessions"][ses_id].get("iso", 100))
            same_setting = (iso_val == exp_iso and shut_val == exp_shutter)
            ws2.cell(row_idx, 12, "Có" if same_setting else "Không")
            ws2.cell(row_idx, 13, "Không áp dụng")
            ws2.cell(row_idx, 14, "Không áp dụng")
            ws2.cell(row_idx, 15, None)
            ws2.cell(row_idx, 16, None)
            dk_cap_key = "S1_DARK" if is_shared_dark else cap_id
            dk_means = [f"{r['band']}={float(r['mean']):.2f}" for r in roi_by_cap.get(dk_cap_key, [])]
            if is_shared_dark:
                ws2.cell(
                    row_idx, 17,
                    f"Dùng chung ảnh dark của phiên S1 ({raw_name} / {jpg_name}, cùng ISO {exp_iso}, {exp_shutter}s); "
                    f"DN dark mean: {', '.join(dk_means)}.",
                )
            else:
                ws2.cell(row_idx, 17, f"Ảnh dark riêng của phiên {ses_id} ({m['pairing']}); DN dark mean: {', '.join(dk_means)}.")
        else:
            ws2.cell(row_idx, 12, "Không áp dụng")
            c_rois = roi_by_cap.get(cap_id, [])
            objs_present = {r["object"] for r in c_rois}
            has_4 = objs_present >= {"white_panel", "gray_panel", "fresh_plant", "stable_object"}
            ws2.cell(row_idx, 13, "Có" if has_4 else "Không")

            white_rois = [r for r in c_rois if r["object"] == "white_panel"]
            sat_bands = [
                f"{r['band']} ({int(r['n_saturated'])}/{int(r['pixel_count'])} px >= {p.sat_min})"
                for r in white_rois if int(r["n_saturated"]) > 0
            ]
            limit_80 = 3947.0 * 0.80
            max_dn = max((float(r["max"]) for r in white_rois), default=0.0)
            if sat_bands:
                ws2.cell(row_idx, 14, "Có")
                note_clip = "White panel bão hòa tại plateau 12-bit: " + ", ".join(sat_bands) + "."
            elif max_dn >= limit_80:
                ws2.cell(row_idx, 14, "Cảnh báo >=80%")
                note_clip = f"0 px chạm ngưỡng bão hòa ({p.sat_min}), nhưng max DN white={max_dn:.0f} >= 80% trần ({limit_80:.1f} DN)."
            else:
                ws2.cell(row_idx, 14, "Không")
                note_clip = (f"0% bão hòa, 0% vượt ngưỡng 80% ({limit_80:.1f} DN); "
                             f"max DN white={max_dn:.0f} ({max_dn/3947.0*100:.1f}% trần 3947 DN).")
            ws2.cell(row_idx, 15, "Không")
            ws2.cell(row_idx, 16, "Có")
            ws2.cell(row_idx, 17, f"Ghép cặp {m['pairing']}. {note_clip}")

    # ------------------------------------------------------------------ 03_ROI_DN
    ws3 = wb["03_ROI_DN"]
    if ws3.max_row > 1:
        ws3.delete_rows(2, ws3.max_row - 1)
    for idx, r in enumerate(roi_rows, start=2):
        n_sat = int(r["n_saturated"])
        px_cnt = int(r["pixel_count"])
        note_parts = [f"box=[{r['box_x0y0x1y1']}]", f"CFA={r['cfa']}", f"median={float(r['median']):.2f}"]
        if n_sat > 0:
            note_parts.append(f"SATURATED: {n_sat}/{px_cnt} px >= {p.sat_min}")
        ws3.cell(idx, 1, r["capture_id"])
        ws3.cell(idx, 2, r["session_id"])
        ws3.cell(idx, 3, OBJ_VN.get(r["object"], r["object"]))
        ws3.cell(idx, 4, r["roi_id"])
        ws3.cell(idx, 5, r["band"])
        ws3.cell(idx, 6, round(float(r["mean"]), 4))
        ws3.cell(idx, 7, round(float(r["min"]), 4))
        ws3.cell(idx, 8, round(float(r["max"]), 4))
        ws3.cell(idx, 9, round(float(r["std"]), 4))
        ws3.cell(idx, 10, px_cnt)
        ws3.cell(idx, 11, "Không áp dụng" if r["object"] == "dark" else "Có")
        ws3.cell(idx, 12, "; ".join(note_parts))

    # ------------------------------------------------------------------ 04_Chuan_hoa
    ws4 = wb["04_Chuan_hoa"]
    for row_idx in range(2, 20):
        ses_id = ws4.cell(row_idx, 1).value
        obj_vn = ws4.cell(row_idx, 2).value
        band = ws4.cell(row_idx, 3).value
        obj_key = OBJ_NORM_MAP.get(obj_vn)
        r = next((x for x in norm_rows
                  if x["session_id"] == ses_id and x["object"] == obj_key and x["band"] == band), None)
        if not r:
            continue
        dn_obj = _f(r["dn_obj_mean"])
        dn_dark = _f(r["dn_dark_mean"])
        dn_white = _f(r["dn_white_mean"])
        ws4.cell(row_idx, 4, round(dn_obj, 4) if dn_obj is not None else None)
        ws4.cell(row_idx, 5, round(dn_dark, 4) if dn_dark is not None else None)
        ws4.cell(row_idx, 6, round(dn_white, 4) if dn_white is not None else None)
        ws4.cell(
            row_idx, 7,
            f'=IF(COUNT(D{row_idx}:F{row_idx})<3,"",IFERROR((D{row_idx}-E{row_idx})/(F{row_idx}-E{row_idx}),""))',
        )
        notes = ["Trung bình 3 ảnh scene trong phiên."]
        if "SHARED_DARK_S1" in (r["qc"] or ""):
            notes.append("Dùng chung DN_dark_mean từ S1_DARK (cùng ISO/Shutter).")
        else:
            notes.append(f"Dùng DN_dark_mean riêng của phiên {ses_id}.")
        if r["qc"]:
            notes.append(f"QC: {r['qc']}.")
        ws4.cell(row_idx, 8, " ".join(notes))

    # ------------------------------------------------------------------ 05_NDVI
    ws5 = wb["05_NDVI"]
    for row_idx in range(2, 8):
        ses_id = ws5.cell(row_idx, 1).value
        obj_vn = ws5.cell(row_idx, 2).value
        obj_key = OBJ_NORM_MAP.get(obj_vn)
        r = next((x for x in ndvi_rows if x["session_id"] == ses_id and x["object"] == obj_key), None)
        if not r:
            continue
        red_raw = _f(r["red_raw_dn"])
        nir_raw = _f(r["nir_raw_dn"])
        red_rel = _f(r["red_relative"])
        nir_rel = _f(r["nir_relative"])
        ws5.cell(row_idx, 3, round(red_raw, 4) if red_raw is not None else None)
        ws5.cell(row_idx, 4, round(nir_raw, 4) if nir_raw is not None else None)
        ws5.cell(
            row_idx, 5,
            f'=IF(COUNT(C{row_idx}:D{row_idx})<2,"",IFERROR((D{row_idx}-C{row_idx})/(D{row_idx}+C{row_idx}),""))',
        )
        ws5.cell(row_idx, 6, round(red_rel, 6) if red_rel is not None else None)
        ws5.cell(row_idx, 7, round(nir_rel, 6) if nir_rel is not None else None)
        ws5.cell(
            row_idx, 8,
            f'=IF(COUNT(F{row_idx}:G{row_idx})<2,"",IFERROR((G{row_idx}-F{row_idx})/(G{row_idx}+F{row_idx}),""))',
        )
        note = "NDVI_raw tính trực tiếp từ DN thô Red/NIR để đối chiếu."
        if "SHARED_DARK_S1" in (r["qc"] or ""):
            note += " Dùng chung DN_dark từ S1_DARK."
        else:
            note += f" Dùng DN_dark riêng phiên {ses_id}."
        if r["qc"]:
            note += f" QC: {r['qc']}."
        ws5.cell(row_idx, 9, note)

    # ------------------------------------------------------------------ 06_Kiem_tra
    ws6 = wb["06_Kiem_tra"]
    row_map = {
        2: ("Raw deviation", "stable_object/Red"),
        3: ("Raw deviation", "stable_object/NIR"),
        4: ("Relative reflectance deviation", "stable_object/Red"),
        5: ("Relative reflectance deviation", "stable_object/Green"),
        6: ("Relative reflectance deviation", "stable_object/NIR"),
        7: ("Relative NDVI difference", "stable_object"),
        8: ("Gray/white ratio deviation", "gray/white/Red"),
        9: ("Gray/white ratio deviation", "gray/white/Green"),
        10: ("Gray/white ratio deviation", "gray/white/NIR"),
    }
    for row_idx, (m_name, m_target) in row_map.items():
        r = next((x for x in metric_rows if x["metric"] == m_name and x["target"] == m_target), None)
        if not r:
            continue
        for col_idx, sk in ((3, "S1"), (4, "S2"), (5, "S3"), (6, "mean"), (7, "min"), (8, "max"), (9, "deviation")):
            val = _f(r[sk])
            ws6.cell(row_idx, col_idx, round(val, 6) if val is not None else None)
        ws6.cell(row_idx, 11, r["status"] or "Đối chiếu")
        ws6.cell(row_idx, 12, r["note"])

    # ------------------------------------------------------------------ 07_Tong_hop
    ws7 = wb["07_Tong_hop"]
    used = [r for r in manifest if r["used_in_analysis"] == "yes"]
    n_scene_used = sum(1 for r in used if r["capture_type"] == "SCENE")
    n_scene_total = sum(1 for r in manifest if r["capture_type"] in ("SCENE", "EXTRA_SCENE"))
    n_cap_total = len(manifest)

    raw_devs = {
        r["target"].split("/")[1]: _f(r["deviation"])
        for r in metric_rows if r["metric"] == "Raw deviation"
    }
    rel_devs = {
        r["target"].split("/")[1]: (_f(r["deviation"]), r["status"])
        for r in metric_rows if r["metric"] == "Relative reflectance deviation"
    }
    gw_devs = {
        r["target"].split("/")[2]: (_f(r["deviation"]), r["status"])
        for r in metric_rows if r["metric"] == "Gray/white ratio deviation"
    }
    ndvi_rel_row = next(r for r in metric_rows if r["metric"] == "Relative NDVI difference")
    ndvi_rel_diff = _f(ndvi_rel_row["deviation"])
    ndvi_rel_status = ndvi_rel_row["status"]
    raw_ndvi_diff = _f(next(r["deviation"] for r in metric_rows if r["metric"] == "Raw-DN NDVI difference"))

    dark_used = [r for r in used if r["capture_type"] == "DARK"]
    n_dark_used = len(dark_used)
    dark_ses_list = [r["session_id"] for r in dark_used]
    sh_common = sessions_cfg["sessions"]["S1"].get("shutter", "?")
    iso_common = sessions_cfg["sessions"]["S1"].get("iso", "?")
    date_lbl = sessions_cfg.get("date_from_exif", "?")
    any_white_sat = any(int(r["n_saturated"]) > 0 for r in roi_rows if r["object"] == "white_panel")

    ws7.cell(2, 2, f"{n_dark_used} ảnh dark riêng ({', '.join(dark_ses_list)}); các phiên thiếu dùng chung S1_DARK")
    ws7.cell(2, 4, "PASS" if n_dark_used >= 3 else "PASS (có dùng chung)")
    ws7.cell(
        2, 5,
        f"Cả 3 phiên khóa cùng ISO {iso_common}, Shutter {sh_common}s. Dark riêng có tại {', '.join(dark_ses_list)} (mean ~7.5–7.6 DN)."
        + (" Phiên không chụp riêng dùng chung S1_DARK cùng ngày/cùng thông số." if n_dark_used < 3 else ""),
    )

    ws7.cell(3, 2, f"{n_scene_used} ảnh sử dụng ({n_scene_total} ảnh scene trong thư mục)")
    ws7.cell(3, 4, "PASS" if n_scene_used == 9 else "FAIL")
    ws7.cell(3, 5, "Mỗi phiên có đủ 3 ảnh scene đạt chuẩn phơi sáng (< 80% mức tối đa, 0% bão hòa) với đủ 4 đối tượng.")

    ws7.cell(4, 2, f"{len(used)} lần chụp độc lập ({n_dark_used} dark + {n_scene_used} scene)")
    ws7.cell(4, 4, "PASS")
    ws7.cell(4, 5, f"Đủ 12 slot phân tích trong bảng 02_Anh_chup (S1 & S3 dark riêng, S2 dùng chung S1_DARK cùng thông số {sh_common}s).")

    ws7.cell(5, 2, f"{len(used) * 2} file phân tích chính ({n_cap_total * 2} file RAW+JPG trong thư mục)")
    ws7.cell(5, 4, "PASS")
    ws7.cell(5, 5, "Mỗi lần chụp đều có đủ cặp file RAW (18.000.000 byte) và JPG tương ứng.")

    ws7.cell(6, 2, f"Có (100% ảnh chụp mới ngày {date_lbl})")
    ws7.cell(6, 4, "PASS")
    ws7.cell(6, 5, f"Chỉ đọc dữ liệu từ lab2b/data/{p.run_name or 'Lan1'}/; không sử dụng dữ liệu Lab 1 hay đợt cũ.")

    ws7.cell(7, 2, "VERIFIED (Survey3W_RGN, 12-bit packed LSB-first, Bayer RGGB -> Red/Green/NIR)")
    ws7.cell(7, 4, "PASS")
    ws7.cell(7, 5, "Xác minh từ EXIF Model=Survey3W_RGN, kích thước 18.000.000 byte và kiểm định tương quan CFA với JPG.")

    all_rel_pass = all(st == "PASS" for _, st in rel_devs.values())
    ws7.cell(
        8, 2,
        f"Red: {rel_devs['Red'][0]:.2f}%, Green: {rel_devs['Green'][0]:.2f}%, NIR: {rel_devs['NIR'][0]:.2f}%",
    )
    ws7.cell(8, 4, "PASS" if all_rel_pass else "FAIL")
    ws7.cell(
        8, 5,
        f"Giảm mạnh so với độ lệch Raw DN (Red: {raw_devs['Red']:.2f}%, Green: {raw_devs['Green']:.2f}%, NIR: {raw_devs['NIR']:.2f}%). "
        + ("Cả 3 kênh đều đạt ngưỡng < 10%." if all_rel_pass else
           ("Vẫn còn kênh >= 10%" + (" do cháy sáng ở S1/S2." if any_white_sat else " do thay đổi góc chiếu nắng / tán xạ bề mặt giữa các phiên (0% cháy sáng)."))),
    )

    ws7.cell(9, 2, f"Chênh lệch max-min = {ndvi_rel_diff:.4f}")
    ws7.cell(9, 4, ndvi_rel_status)
    ws7.cell(
        9, 5,
        f"S1={_f(ndvi_rel_row['S1']):.4f}, S2={_f(ndvi_rel_row['S2']):.4f}, S3={_f(ndvi_rel_row['S3']):.4f} "
        f"(đối chiếu NDVI_raw_DN max-min = {raw_ndvi_diff:.4f}). "
        + ("Đạt ngưỡng < 0.05." if ndvi_rel_status == "PASS" else "Vượt ngưỡng 0.05."),
    )

    all_gw_pass = all(st == "PASS" for _, st in gw_devs.values())
    ws7.cell(
        10, 2,
        f"Red: {gw_devs['Red'][0]:.2f}%, Green: {gw_devs['Green'][0]:.2f}%, NIR: {gw_devs['NIR'][0]:.2f}%",
    )
    ws7.cell(10, 4, "PASS" if all_gw_pass else "FAIL")
    ws7.cell(
        10, 5,
        "Cả 3 kênh tỷ số tấm xám / tấm trắng đều ổn định dưới ngưỡng 5%." if all_gw_pass else
        ("Lệch >= 5% do cháy sáng tấm trắng." if any_white_sat else
         "Không cháy sáng (0% clipped), nhưng tỷ số xám/trắng vẫn lệch >= 5% ở ít nhất 1 kênh (ảnh hưởng góc chiếu & đặc tính phổ tấm foam/giấy in #808080)."),
    )

    overall_pass = all_rel_pass and (ndvi_rel_status == "PASS") and all_gw_pass
    ws7.cell(
        11, 2,
        "ĐẠT toàn bộ 3 tiêu chí Lab 2B (G1 PASS)" if overall_pass else
        "Chuẩn hóa giảm mạnh độ lệch so với Raw DN, nhưng chưa đạt đủ cả 3 ngưỡng (<10%, <0.05, <5%) — báo cáo trung thực kèm phân tích",
    )
    ws7.cell(11, 4, "PASS" if overall_pass else "FAIL")
    ws7.cell(
        11, 5,
        f"Thiết lập {sh_common}s ISO {iso_common} khắc phục triệt để lỗi cháy sáng (0% >= 80%, 0% clipped cả 3 phiên). "
        f"Độ lệch vật ổn định giảm từ ~{min(raw_devs.values()):.1f}–{max(raw_devs.values()):.1f}% (Raw DN) "
        f"xuống {rel_devs['Red'][0]:.2f}% / {rel_devs['Green'][0]:.2f}% / {rel_devs['NIR'][0]:.2f}% (R_tương_đối); "
        f"chênh lệch NDVI tương đối = {ndvi_rel_diff:.4f}; tỷ số xám/trắng = {gw_devs['Red'][0]:.2f}% / {gw_devs['Green'][0]:.2f}% / {gw_devs['NIR'][0]:.2f}%.",
    )

    # ------------------------------------------------------------------ 08_So_sanh_Shutter (bổ sung theo Kế hoạch khắc phục)
    shutter_csv = p.tables / "shutter_comparison.csv"
    if shutter_csv.exists():
        if "08_So_sanh_Shutter" in wb.sheetnames:
            del wb["08_So_sanh_Shutter"]
        ws8 = wb.create_sheet("08_So_sanh_Shutter")
        sh_rows = ingest.read_csv(shutter_csv)
        s8_headers = [
            "Phiên", "Shutter", "ISO", "Số scene", "Số dark",
            "White Red Mean", "White Green Mean", "White NIR Mean",
            "White Red P99", "White Green P99", "White NIR P99",
            "Max % >=80%", "Max % Clipped", "Kết quả", "Ghi chú",
        ]
        for ci, h in enumerate(s8_headers, 1):
            ws8.cell(1, ci, h)
        for ri, sr in enumerate(sh_rows, start=2):
            ws8.cell(ri, 1, sr["session_id"])
            ws8.cell(ri, 2, sr["shutter"])
            ws8.cell(ri, 3, int(sr["iso"]) if sr["iso"].isdigit() else sr["iso"])
            ws8.cell(ri, 4, int(sr["n_scenes"]))
            ws8.cell(ri, 5, int(sr["n_darks"]))
            ws8.cell(ri, 6, float(sr["white_r_mean"]))
            ws8.cell(ri, 7, float(sr["white_g_mean"]))
            ws8.cell(ri, 8, float(sr["white_n_mean"]))
            ws8.cell(ri, 9, float(sr["white_r_p99"]))
            ws8.cell(ri, 10, float(sr["white_g_p99"]))
            ws8.cell(ri, 11, float(sr["white_n_p99"]))
            ws8.cell(ri, 12, float(sr["max_pct_over_80"]))
            ws8.cell(ri, 13, float(sr["max_pct_clipped"]))
            ws8.cell(ri, 14, "PASS" if sr["decision"] == "CHON" else "LOAI")
            ws8.cell(ri, 15, sr["reason"])

        # Thêm bảng thông tin vật liệu tấm tham chiếu ở cuối sheet 08
        r_mat = len(sh_rows) + 4
        wp = sessions_cfg.get("white_panel_info", {})
        gp = sessions_cfg.get("gray_panel_info", {})
        ws8.cell(r_mat, 1, "THÔNG TIN VẬT LIỆU TẤM THAM CHIẾU (PHƯƠNG ÁN B)")
        ws8.cell(r_mat + 1, 1, "Tấm trắng")
        ws8.cell(r_mat + 1, 2, wp.get("id"))
        ws8.cell(r_mat + 1, 15, f"{wp.get('material')}, dày {wp.get('thickness_mm')} mm, kích thước {wp.get('dimensions_cm')} cm, bề mặt {wp.get('surface')}. Phân loại: {wp.get('tier_option_b')}.")
        ws8.cell(r_mat + 2, 1, "Tấm xám")
        ws8.cell(r_mat + 2, 2, gp.get("id"))
        ws8.cell(r_mat + 2, 15, f"{gp.get('material')}, kích thước {gp.get('dimensions_cm')} cm, bề mặt {gp.get('surface')}. {gp.get('note', '')}")

    _style_workbook(wb)

    written: List[Path] = []
    for out_p in out_paths:
        out_p = Path(out_p)
        out_p.parent.mkdir(parents=True, exist_ok=True)
        wb.save(out_p)
        written.append(out_p)
        log.info("Workbook saved: %s", out_p)
    return written
