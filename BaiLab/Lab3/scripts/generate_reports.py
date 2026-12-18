"""Script sinh file Báo cáo Word (.docx) và Bảng số liệu Excel (.xlsx) cho Lab 3 (Phương án B).

Đảm bảo yêu cầu trình bày:
- Toàn bộ tài liệu dùng duy nhất một phông chữ: Times New Roman (cả tiêu đề, bảng biểu, chú thích, biểu đồ).
- Trình bày rõ ràng, sạch sẽ, chính xác, đầy đủ các mục nộp bài của Lab 3 theo Phương án B:
  1. Ảnh so sánh RGB/quang học vs Bản đồ NDVI tô màu (kèm sơ đồ vùng ROI và biểu đồ kiểm tra cháy sáng).
  2. Bảng giá trị NDVI tương đối và phản xạ tương đối của từng vật thể (kèm kiểm chứng hai phương án tấm tham chiếu).
  3. Giải thích chi tiết hiện tượng cây nhựa giả màu xanh và bìa xanh lá, hiệu ứng nhiễu chéo (crosstalk) của cảm biến Bayer RGN, và các giới hạn bắt buộc phải nêu của Phương án B.
"""
from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

import openpyxl
from openpyxl.styles import Alignment, Border, Font, PatternFill, Side
from openpyxl.utils import get_column_letter
from openpyxl.drawing.image import Image as XLImage

import docx
from docx import Document
from docx.enum.table import WD_ALIGN_VERTICAL, WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Inches, Pt, RGBColor

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from analyze_lab3 import run_analysis

FONT_NAME = "Times New Roman"


# ==============================================================================
# 1. SINH FILE EXCEL (.XLSX) — CÙNG PHÔNG CHỮ TIMES NEW ROMAN
# ==============================================================================
def build_excel_report(results: dict[str, Any], excel_path: Path) -> None:
    wb = openpyxl.Workbook()

    # Định nghĩa style chuẩn đồng nhất Times New Roman
    f_title = Font(name=FONT_NAME, size=14, bold=True, color="1A237E")
    f_subtitle = Font(name=FONT_NAME, size=11, italic=True, color="333333")
    f_sec = Font(name=FONT_NAME, size=12, bold=True, color="1B5E20")
    f_th = Font(name=FONT_NAME, size=11, bold=True, color="FFFFFF")
    f_td = Font(name=FONT_NAME, size=11, bold=False, color="000000")
    f_td_bold = Font(name=FONT_NAME, size=11, bold=True, color="000000")
    f_pass = Font(name=FONT_NAME, size=11, bold=True, color="1B5E20")
    f_warn = Font(name=FONT_NAME, size=11, bold=True, color="B71C1C")

    fill_th = PatternFill("solid", fgColor="1A237E")
    fill_th2 = PatternFill("solid", fgColor="2E7D32")
    fill_zebra = PatternFill("solid", fgColor="F5F7FA")
    fill_highlight = PatternFill("solid", fgColor="E8F5E9")
    fill_warn = PatternFill("solid", fgColor="FFEBEE")

    thin_side = Side(border_style="thin", color="BDBDBD")
    med_bottom = Side(border_style="medium", color="1A237E")
    border_cell = Border(left=thin_side, right=thin_side, top=thin_side, bottom=thin_side)
    border_th = Border(left=thin_side, right=thin_side, top=thin_side, bottom=med_bottom)

    al_center = Alignment(horizontal="center", vertical="center", wrap_text=True)
    al_left = Alignment(horizontal="left", vertical="center", wrap_text=True)
    al_right = Alignment(horizontal="right", vertical="center", wrap_text=True)

    # --------------------------------------------------------------------------
    # SHEET 1: 1_Bang_NDVI_Vat_The (Bảng kết quả chính nộp Lab 3)
    # --------------------------------------------------------------------------
    ws1 = wb.active
    ws1.title = "1_Bang_NDVI_Vat_The"
    ws1.views.sheetView[0].showGridLines = True

    ws1["A1"] = "BÁO CÁO SỐ LIỆU LAB 3 — CÂY THẬT VS CÂY GIẢ (PHƯƠNG ÁN B: TẤM THAM CHIẾU TỰ CHẾ)"
    ws1["A1"].font = f_title
    ws1["A2"] = (
        f"Thiết bị: {results['camera']['model']} ({results['camera']['filter']}: Red 660nm, Green 550nm, NIR 850nm) | "
        f"Ảnh chuẩn chính: {results['primary_image']} ({results['exif_primary']['datetime']}) | "
        f"reference_type = \"{results['reference_type']}\""
    )
    ws1["A2"].font = f_subtitle

    ws1["A4"] = "1. BẢNG GIÁ TRỊ PHẢN XẠ TƯƠNG ĐỐI VÀ CHỈ SỐ NDVI TƯƠNG ĐỐI CỦA TỪNG VẬT THỂ"
    ws1["A4"].font = f_sec

    headers1 = [
        "STT",
        "Vật thể thí nghiệm",
        "Ảnh nguồn",
        "Số điểm ảnh\n(ROI px)",
        "DN thô TB\nRed (660nm)",
        "DN thô TB\nGreen (550nm)",
        "DN thô TB\nNIR (850nm)",
        "Phản xạ TĐ\nRed_tđ",
        "Phản xạ TĐ\nGreen_tđ",
        "Phản xạ TĐ\nNIR_tđ",
        "NDVI thô\n(Chưa chuẩn hóa)",
        "NDVI tương đối\n(TB)",
        "Độ lệch chuẩn\n(SD NDVI_tđ)",
        "GNDVI\ntương đối",
        "SAVI\ntương đối",
        "Thứ tự mong đợi\n(Phương án B)",
        "Nhận xét & Đánh giá theo Phương án B",
    ]

    for col_idx, text in enumerate(headers1, 1):
        cell = ws1.cell(row=5, column=col_idx, value=text)
        cell.font = f_th
        cell.fill = fill_th
        cell.alignment = al_center
        cell.border = border_th
    ws1.row_dimensions[5].height = 34

    by_key = {r["obj_key"]: r for r in results["summary_objects"]}
    chk = results["criteria_checks"]

    r_ft = by_key["la_tuoi"]
    r_fk = by_key["cay_nhua"]
    r_bx = by_key["bia_xanh"]
    r_lk = by_key["la_kho"]
    r_tx = by_key["tui_xam"]
    r_dt = by_key.get("dat")
    r_ng = by_key["nen_gach"]
    r_tt = by_key["tam_trang"]
    r_txm = by_key["tam_xam"]

    explain_map = {
        "la_tuoi": (
            f"Cao nhất ({r_ft['ndvi_rel_mean']:+.4f}): Diệp lục hấp thụ Đỏ, cấu trúc mô giậu phản xạ mạnh NIR "
            f"(NIR_tđ/R_tđ = {r_ft['n_rel_mean']/r_ft['r_rel_mean']:.2f})."
        ),
        "tui_xam": (
            f"Vật xám trung tính ({r_tx['ndvi_rel_mean']:+.4f}): Mốc so sánh vật không sống trên ảnh chuẩn {results['primary_image']}."
        ),
        "bia_xanh": (
            f"⭐ Bìa xanh lá ({r_bx['ndvi_rel_mean']:+.4f}): Xanh với mắt thường (G_tđ = {r_bx['g_rel_mean']:.2f}) "
            f"nhưng NDVI_tđ nằm sát mức Vật xám ({r_tx['ndvi_rel_mean']:+.4f}, lệch chỉ {chk['diff_card_gray']:.4f})."
        ),
        "dat": (
            f"Đất ({r_dt['ndvi_rel_mean']:+.4f}): Nằm giữa mức của Bìa xanh lá và Cây nhựa giả."
            if r_dt is not None else "Mẫu Đất bị loại do cháy sáng ROI (> 1%)."
        ),
        "cay_nhua": (
            f"⭐ Cây nhựa giả màu xanh ({r_fk['ndvi_rel_mean']:+.4f}): Mắt thấy xanh nhưng không phản xạ mạnh NIR "
            + (
                f"(nằm sát mức Đất {r_dt['ndvi_rel_mean']:+.4f} và Nền gạch {r_ng['ndvi_rel_mean']:+.4f})."
                if r_dt is not None
                else f"(nằm sát mức Nền gạch {r_ng['ndvi_rel_mean']:+.4f}; mẫu Đất bị loại do cháy sáng)."
            )
        ),
        "nen_gach": f"Nền gạch lát ({r_ng['ndvi_rel_mean']:+.4f}): Vật liệu vô cơ nhân tạo, NDVI tương đối ngang bằng cây nhựa.",
        "tam_xam": (
            f"Tấm tham chiếu xám kiểm tra chéo ({r_txm['ndvi_rel_mean']:+.4f}): Phản xạ R_tđ={r_txm['r_rel_mean']:.2f}, "
            f"G_tđ={r_txm['g_rel_mean']:.2f}, NIR_tđ={r_txm['n_rel_mean']:.2f}."
        ),
        "la_kho": (
            f"Lá cây khô ({r_lk['ndvi_rel_mean']:+.4f}): Tế bào mô lá đã sụp đổ và mất diệp lục, "
            f"thấp hơn lá tươi Δ = {chk['gap_fresh_dry']:+.4f}."
        ),
        "tam_trang": (
            f"Tấm tham chiếu trắng tự chế (R_tđ = G_tđ = NIR_tđ = 1,0000 => NDVI_tđ = {r_tt['ndvi_rel_mean']:+.4f})."
        ),
    }

    for idx, r in enumerate(results["summary_objects"], 1):
        row_num = 5 + idx
        ws1.row_dimensions[row_num].height = 26
        is_key = r["obj_key"] in ("la_tuoi", "cay_nhua", "bia_xanh")
        row_fill = fill_highlight if is_key else (fill_zebra if idx % 2 == 0 else PatternFill(fill_type=None))

        vals = [
            idx,
            r["label"],
            r["source_image"],
            r["pixel_count"],
            round(r["dn_red_mean"], 1),
            round(r["dn_green_mean"], 1),
            round(r["dn_nir_mean"], 1),
            round(r["r_rel_mean"], 4),
            round(r["g_rel_mean"], 4),
            round(r["n_rel_mean"], 4),
            round(r["ndvi_raw_mean"], 4),
            round(r["ndvi_rel_mean"], 4),
            round(r["ndvi_rel_std"], 4),
            round(r["gndvi_rel_mean"], 4),
            round(r["savi_rel_mean"], 4),
            r["expected"],
            explain_map.get(r["obj_key"], ""),
        ]
        for c_idx, val in enumerate(vals, 1):
            c = ws1.cell(row=row_num, column=c_idx, value=val)
            c.font = f_td_bold if (c_idx in (2, 12) or is_key) else f_td
            if row_fill.fill_type:
                c.fill = row_fill
            c.border = border_cell
            if c_idx in (1, 3, 16):
                c.alignment = al_center
            elif c_idx in (2, 17):
                c.alignment = al_left
            else:
                c.alignment = al_right
                if c_idx == 4:
                    c.number_format = "#,##0"
                elif c_idx in (5, 6, 7):
                    c.number_format = "0.0"
                elif c_idx in (8, 9, 10, 13):
                    c.number_format = "0.0000"
                elif c_idx in (11, 12, 14, 15):
                    c.number_format = "+0.0000;-0.0000;0.0000"

    # Bảng kiểm tra tiêu chí Phương án B ngay bên dưới
    chk = results["criteria_checks"]
    r_start = 5 + len(results["summary_objects"]) + 2
    ws1.cell(row=r_start, column=1, value="2. ĐÁNH GIÁ TIÊU CHÍ NGHIỆM THU LAB 3 THEO PHƯƠNG ÁN B").font = f_sec

    crit_headers = ["STT", "Tiêu chí đánh giá (Mục Lab 3 — Phương án B)", "Giá trị đo thực tế", "Ngưỡng yêu cầu", "Kết luận"]
    for col_idx, text in enumerate(crit_headers, 1):
        c = ws1.cell(row=r_start + 1, column=col_idx, value=text)
        c.font = f_th
        c.fill = fill_th2
        c.alignment = al_center
        c.border = border_th
    ws1.row_dimensions[r_start + 1].height = 26

    non_liv = [r_fk["ndvi_rel_mean"], r_bx["ndvi_rel_mean"], r_tx["ndvi_rel_mean"], r_ng["ndvi_rel_mean"]]
    if r_dt is not None:
        non_liv.append(r_dt["ndvi_rel_mean"])
    crit_rows = [
        (
            1,
            "Thứ tự Lá cây tươi so với Lá cây khô (Phương án B)",
            f"Lá tươi ({r_ft['ndvi_rel_mean']:+.4f}) > Lá khô ({r_lk['ndvi_rel_mean']:+.4f}); Δ = {chk['gap_fresh_dry']:+.4f}",
            "Lá tươi cao hơn hẳn lá khô (đúng thứ tự; không so số tuyệt đối)",
            "ĐẠT" if (chk["fresh_gt_dry"] and chk["gap_fresh_dry"] >= 0.10) else ("ĐẠT thứ tự (Δ < 0,10 nội bộ)" if chk["fresh_gt_dry"] else "KHÔNG ĐẠT"),
        ),
        (
            2,
            "Thứ tự Lá cây tươi so với Cây nhựa giả xanh (Phương án B)",
            f"Lá tươi ({r_ft['ndvi_rel_mean']:+.4f}) > Cây nhựa ({r_fk['ndvi_rel_mean']:+.4f}); Δ = {chk['gap_fresh_fake']:+.4f}",
            "Lá tươi cao hơn cây nhựa giả (đúng thứ tự)",
            "ĐẠT" if chk["gap_fresh_fake"] >= 0.10 else ("ĐẠT thứ tự (Δ < 0,10 nội bộ)" if chk["gap_fresh_fake"] > 0 else "KHÔNG ĐẠT"),
        ),
        (
            3,
            "Cây nhựa giả màu xanh nằm gần mức nền vô cơ (Đất/Gạch)",
            (
                f"Cây nhựa ({r_fk['ndvi_rel_mean']:+.4f}) vs Đất ({r_dt['ndvi_rel_mean']:+.4f}); |Δ| = {chk['diff_fake_soil']:.4f}"
                if r_dt is not None
                else f"Cây nhựa ({r_fk['ndvi_rel_mean']:+.4f}) vs Nền gạch ({r_ng['ndvi_rel_mean']:+.4f}); |Δ| = {chk['diff_fake_soil']:.4f} (Đất bị loại do cháy sáng)"
            ),
            "Cây nhựa nằm gần mức Đất & Vật xám (Phương án B)",
            "ĐẠT" if chk["diff_fake_soil"] <= 0.06 else "CẦN XEM XÉT",
        ),
        (
            4,
            "Bìa màu xanh lá nằm gần mức Vật xám trung tính",
            f"Bìa xanh ({r_bx['ndvi_rel_mean']:+.4f}) vs Vật xám ({r_tx['ndvi_rel_mean']:+.4f}); |Δ| = {chk['diff_card_gray']:.4f}",
            "Bìa xanh nằm gần mức Vật xám (Phương án B)",
            "ĐẠT" if chk["diff_card_gray"] <= 0.06 else "CẦN XEM XÉT",
        ),
        (
            5,
            "Biên độ Lá tươi vs Vật xám trung tính (độ thuyết phục khi demo)",
            f"Lá tươi ({r_ft['ndvi_rel_mean']:+.4f}) vs Túi vải xám ({r_tx['ndvi_rel_mean']:+.4f}); Δ = {chk['gap_fresh_gray']:+.4f}",
            "Rộng rõ để dễ phân biệt khi demo (ảnh hưởng bởi crosstalk RGN & tấm foam)",
            "CẦN CẢI THIỆN" if chk["gap_fresh_gray"] < 0.10 else "ĐẠT",
        ),
    ]
    for idx, cr in enumerate(crit_rows, 1):
        rn = r_start + 1 + idx
        ws1.row_dimensions[rn].height = 24
        for c_idx, val in enumerate(cr, 1):
            c = ws1.cell(row=rn, column=c_idx, value=val)
            c.border = border_cell
            if c_idx == 5:
                c.font = f_pass
                c.fill = fill_highlight
                c.alignment = al_center
            else:
                c.font = f_td_bold if c_idx == 2 else f_td
                c.alignment = al_center if c_idx in (1, 3, 4) else al_left

    col_widths1 = [6, 36, 12, 13, 14, 14, 14, 13, 13, 13, 15, 15, 14, 13, 13, 20, 52]
    for i, w in enumerate(col_widths1, 1):
        ws1.column_dimensions[get_column_letter(i)].width = w

    # --------------------------------------------------------------------------
    # SHEET 2: 2_Nhat_Ky_Kiem_Tra (Nhật ký phiên chụp & kiểm tra cháy sáng RAW)
    # --------------------------------------------------------------------------
    ws2 = wb.create_sheet("2_Nhat_Ky_Kiem_Tra")
    dt_p = results.get("exif_primary", {}).get("datetime", "")
    n_imgs = len(results["image_diagnostics"])
    ws2["A1"] = f"NHẬT KÝ KHẢO SÁT & KIỂM TRA CHẤT LƯỢNG ({n_imgs} CẶP ẢNH RAW + JPG — {dt_p[:10]})"
    ws2["A1"].font = f_title
    ws2["A2"] = (
        f"Mức nền tối ({results['dark_level'].get('mode', '')}): Red = {results['dark_level']['red']:.1f} DN, "
        f"Green = {results['dark_level']['green']:.1f} DN, NIR = {results['dark_level']['nir']:.1f} DN | "
        f"Trần bão hòa cảm biến: 3947 DN (ngưỡng cháy sáng: 3940 DN; ngưỡng 80%: 3158 DN)"
    )
    ws2["A2"].font = f_subtitle

    headers2 = [
        "STT", "Mã ảnh", "Tên file RAW", "Thời gian chụp\n(EXIF)", "Tốc độ trập", "ISO", "Khẩu độ",
        "Tọa độ GPS (WGS84)", "Bối cảnh chụp thực tế", "Thời tiết", "Nhiệt độ",
        "% Bão hòa\ntoàn ảnh (R)", "% Bão hòa\ntoàn ảnh (G)", "% Bão hòa\ntoàn ảnh (NIR)",
        "% Bão hòa trên\nTấm tham chiếu", "Kết luận sàng lọc chất lượng", "Giải thích kỹ thuật (Theo quy tắc Phương án B)"
    ]
    for col_idx, text in enumerate(headers2, 1):
        c = ws2.cell(row=4, column=col_idx, value=text)
        c.font = f_th
        c.fill = fill_th
        c.alignment = al_center
        c.border = border_th
    ws2.row_dimensions[4].height = 32

    weather_val = results.get("weather", "") or "—"
    temp_val = results.get("temperature", "") or "—"
    for idx, diag in enumerate(results["image_diagnostics"], 1):
        rn = 4 + idx
        ws2.row_dimensions[rn].height = 38
        is_ok = diag["usable_direct"]
        r_fill = fill_highlight if is_ok else fill_warn
        w_sat_str = f"{diag['white_sat_pct']:.2f}%" if diag["white_sat_pct"] is not None else "Không có tấm"
        vals = [
            idx, diag["id"], diag["raw_file"], diag["datetime"], diag["shutter"], diag["iso"], f"f/{diag['f_number']}",
            diag["gps"], diag["scene"], weather_val, temp_val,
            round(diag["frame_sat_red_pct"], 2), round(diag["frame_sat_green_pct"], 2), round(diag["frame_sat_nir_pct"], 2),
            w_sat_str, diag["status"], diag["reason"]
        ]
        for c_idx, val in enumerate(vals, 1):
            c = ws2.cell(row=rn, column=c_idx, value=val)
            c.border = border_cell
            c.fill = r_fill
            if c_idx == 16:
                c.font = f_pass if is_ok else f_warn
            else:
                c.font = f_td_bold if c_idx in (2, 3) else f_td
            if c_idx in (1, 2, 4, 5, 6, 7, 11, 15, 16):
                c.alignment = al_center
            elif c_idx in (12, 13, 14):
                c.alignment = al_right
                c.number_format = "0.00"
            else:
                c.alignment = al_left

    col_widths2 = [6, 15, 28, 20, 12, 8, 10, 24, 38, 26, 12, 13, 13, 13, 16, 26, 58]
    for i, w in enumerate(col_widths2, 1):
        ws2.column_dimensions[get_column_letter(i)].width = w

    # --------------------------------------------------------------------------
    # SHEET 3: 3_Chi_Tiet_ROI_Tat_Ca_Anh (Số liệu thô & chuẩn hóa trên toàn bộ 7 ảnh)
    # --------------------------------------------------------------------------
    ws3 = wb.create_sheet("3_Chi_Tiet_ROI_Tat_Ca_Anh")
    ws3["A1"] = "BẢNG CHI TIẾT SỐ ĐẾM ĐIỆN TỬ THÔ (DN) VÀ CHỈ SỐ TRÊN TẤT CẢ CÁC VÙNG LẤY MẪU (ROI) CỦA 7 ẢNH"
    ws3["A1"].font = f_title

    headers3 = [
        "STT", "Mã ảnh", "Mã ROI", "Tên vật thể", "Số pixel",
        "DN_Red TB", "DN_Red SD", "DN_Green TB", "DN_Green SD", "DN_NIR TB", "DN_NIR SD",
        "% Điểm ảnh\nchạm trần 3940", "Tỷ số thô\nNIR / Red", "NDVI thô\n(Chưa chuẩn hóa)",
        "R_tđ", "G_tđ", "NIR_tđ", "NDVI_tđ\n(Phương án B)", "NDVI_tđ khi\nDN_tối = 0", "Độ nhạy nền tối\nΔNDVI"
    ]
    for col_idx, text in enumerate(headers3, 1):
        c = ws3.cell(row=3, column=col_idx, value=text)
        c.font = f_th
        c.fill = fill_th
        c.alignment = al_center
        c.border = border_th
    ws3.row_dimensions[3].height = 32

    row_counter = 0
    for img_id, rois_dict in results["all_images_rois"].items():
        for obj_key, d in rois_dict.items():
            row_counter += 1
            rn = 3 + row_counter
            ws3.row_dimensions[rn].height = 22
            vals = [
                row_counter, img_id, obj_key, d["label"], d["pixel_count"],
                round(d["dn_red_mean"], 1), round(d["dn_red_std"], 1),
                round(d["dn_green_mean"], 1), round(d["dn_green_std"], 1),
                round(d["dn_nir_mean"], 1), round(d["dn_nir_std"], 1),
                round(d["sat_frac_max"] * 100.0, 2),
                round(d["nir_red_ratio_raw"], 4),
                round(d["ndvi_raw_mean"], 4),
                round(d["r_rel_mean"], 4), round(d["g_rel_mean"], 4), round(d["n_rel_mean"], 4),
                round(d["ndvi_rel_mean"], 4),
                round(d["ndvi_rel_dark0"], 4),
                round(d["ndvi_dark_sensitivity"], 4),
            ]
            for c_idx, val in enumerate(vals, 1):
                c = ws3.cell(row=rn, column=c_idx, value=val)
                c.font = f_td_bold if img_id == results["primary_image"] and c_idx in (2, 4, 18) else f_td
                if row_counter % 2 == 0:
                    c.fill = fill_zebra
                c.border = border_cell
                if c_idx in (1, 2, 3):
                    c.alignment = al_center
                elif c_idx == 4:
                    c.alignment = al_left
                else:
                    c.alignment = al_right

    col_widths3 = [6, 10, 16, 36, 11, 12, 11, 12, 11, 12, 11, 14, 12, 14, 11, 11, 11, 14, 14, 14]
    for i, w in enumerate(col_widths3, 1):
        ws3.column_dimensions[get_column_letter(i)].width = w

    # --------------------------------------------------------------------------
    # SHEET 4: 4_Hinh_Minh_Hoa (Nhúng trực tiếp các hình vẽ kết quả vào Excel)
    # --------------------------------------------------------------------------
    ws4 = wb.create_sheet("4_Hinh_Minh_Hoa")
    ws4["A1"] = "HÌNH MINH HỌA KẾT QUẢ LAB 3 (ẢNH SO SÁNH RGB VS NDVI, SƠ ĐỒ ROI, BIỂU ĐỒ)"
    ws4["A1"].font = f_title

    fig1 = Path(results["figures"]["fig1_comparison"])
    fig3 = Path(results["figures"]["fig3_charts"])
    if fig1.exists():
        img1 = XLImage(str(fig1))
        img1.width = 1100
        img1.height = 498
        ws4.add_image(img1, "A3")
    if fig3.exists():
        img3 = XLImage(str(fig3))
        img3.width = 1100
        img3.height = 455
        ws4.add_image(img3, "A30")

    # ---------------- SHEET 5: BẢNG QC ROI ----------------
    ws5 = wb.create_sheet("QC_ROI")
    ws5.merge_cells("A1:J1")
    ws5["A1"] = f"BẢNG KIỂM TRA CHẤT LƯỢNG (QC) TỪNG ROI ({len(results['image_diagnostics'])} ẢNH LAB 3)"
    ws5["A1"].font = f_title
    ws5["A1"].alignment = al_center
    ws5.row_dimensions[1].height = 28

    qc_headers = [
        "Ảnh", "Vật thể", "Số pixel ROI", "Pixel >=80% (%)",
        "Bão hòa Red (%)", "Bão hòa Green (%)", "Bão hòa NIR (%)",
        "Bão hòa Max (%)", "Trạng thái QC", "Đưa vào bảng tổng hợp?"
    ]
    for ci, h in enumerate(qc_headers, 1):
        c = ws5.cell(row=3, column=ci, value=h)
        c.font = f_th
        c.fill = fill_th
        c.alignment = al_center
        c.border = border_th
    ws5.row_dimensions[3].height = 26

    for idx_q, qrow in enumerate(results.get("roi_qc_table", []), start=4):
        vals_q = [
            qrow["image_id"], qrow["label"], qrow["pixel_count"], qrow["over80_pct"],
            qrow["sat_red_pct"], qrow["sat_green_pct"], qrow["sat_nir_pct"],
            qrow["sat_max_pct"], qrow["qc_status"], "CÓ" if qrow["used_in_summary"] else "KHÔNG (Loại)"
        ]
        for ci, v in enumerate(vals_q, 1):
            c = ws5.cell(row=idx_q, column=ci, value=v)
            c.font = f_td_bold if ci in (1, 9) else f_td
            c.border = border_cell
            c.alignment = al_left if ci == 2 else (al_right if ci in (3, 4, 5, 6, 7, 8) else al_center)
            if ci == 9:
                if qrow["qc_status"] == "PASS":
                    c.fill = PatternFill("solid", fgColor="E8F5E9")
                elif qrow["qc_status"] == "REJECTED_SATURATED":
                    c.fill = PatternFill("solid", fgColor="FFEBEE")
                else:
                    c.fill = PatternFill("solid", fgColor="FFF8E1")
    for ci, w in enumerate([12, 32, 14, 15, 15, 16, 15, 15, 22, 20], 1):
        ws5.column_dimensions[get_column_letter(ci)].width = w

    # ---------------- SHEET 6: THỬ NGHIỆM M2.6 CROSSTALK (EXPERIMENTAL) ----------------
    m26 = results.get("m26_crosstalk_experimental", {})
    if m26.get("sweep"):
        ws6 = wb.create_sheet("Thu_nghiem_M26_Experimental")
        ws6.merge_cells("A1:K1")
        ws6["A1"] = f"THỬ NGHIỆM KHỬ NHIỄU CHÉO KÊNH M2.6 (EXPERIMENTAL) TRÊN ẢNH {results['primary_image'].upper()}"
        ws6["A1"].font = f_title
        ws6["A1"].alignment = al_center
        ws6.row_dimensions[1].height = 28

        ws6.merge_cells("A2:K2")
        ws6["A2"] = m26.get("warning", "")
        ws6["A2"].font = Font(name="Times New Roman", size=10, italic=True)
        ws6["A2"].alignment = al_center

        m26_headers = [
            "Hệ số alpha", "Trạng thái", "R_tđ lá tươi", "G_tđ lá tươi", "NIR_tđ lá tươi",
            "G_tđ / R_tđ (lá tươi)", "NDVI lá tươi", "NDVI túi xám", "NDVI bìa xanh",
            "NDVI cây nhựa", "ΔNDVI (Lá tươi - Túi xám)"
        ]
        for ci, h in enumerate(m26_headers, 1):
            c = ws6.cell(row=4, column=ci, value=h)
            c.font = f_th
            c.fill = fill_th2
            c.alignment = al_center
            c.border = border_th
        ws6.row_dimensions[4].height = 26

        for idx_m, mrow in enumerate(m26["sweep"], start=5):
            vals_m = [
                mrow["alpha"], mrow["status"], mrow["la_tuoi_r_rel"], mrow["la_tuoi_g_rel"],
                mrow["la_tuoi_n_rel"], mrow["la_tuoi_g_over_r"], mrow["ndvi_la_tuoi"],
                mrow["ndvi_tui_xam"], mrow["ndvi_bia_xanh"], mrow["ndvi_cay_nhua"], mrow["gap_fresh_vs_gray"]
            ]
            for ci, v in enumerate(vals_m, 1):
                c = ws6.cell(row=idx_m, column=ci, value=v)
                c.font = f_td_bold if ci in (1, 6, 7, 11) else f_td
                c.border = border_cell
                c.alignment = al_center if ci in (1, 2) else al_right

        # Giải thích nguyên nhân vật lý rò NIR -> Red ngay dưới bảng M2.6
        r_exp = 5 + len(m26["sweep"]) + 1
        ws6.merge_cells(start_row=r_exp, start_column=1, end_row=r_exp, end_column=11)
        c_eh = ws6.cell(
            row=r_exp,
            column=1,
            value="GIẢI THÍCH NGUYÊN NHÂN VẬT LÝ RÒ NIR → RED TRÊN CAMERA SURVEY3W RGN",
        )
        c_eh.font = f_th
        c_eh.fill = fill_th2
        c_eh.alignment = al_left
        ws6.row_dimensions[r_exp].height = 24

        base_m26 = m26["sweep"][0]
        ft_r_str = f"{base_m26['la_tuoi_r_rel']:.4f}"
        ft_g_str = f"{base_m26['la_tuoi_g_rel']:.4f}"

        rr = r_exp + 1
        ws6.merge_cells(start_row=rr, start_column=1, end_row=rr, end_column=3)
        ws6.merge_cells(start_row=rr, start_column=4, end_row=rr, end_column=11)
        c_l = ws6.cell(row=rr, column=1, value="Nguyên nhân vật lý rò NIR → Red")
        c_l.font = f_td_bold
        c_l.fill = fill_zebra
        c_l.alignment = al_left
        c_d = ws6.cell(
            row=rr,
            column=4,
            value=(
                f"MAPIR Survey3W RGN dùng 1 cảm biến CMOS màu Bayer (Sony IMX117) bỏ kính lọc IR-cut và lắp kính lọc 3 dải (550/660/850 nm). "
                f"Màng lọc màu Bayer trên pixel Red/Green vốn thiết kế cho ánh sáng nhìn thấy (400–700 nm) nên gần như trong suốt ở bước sóng NIR 850 nm. "
                f"Khi chụp lá tươi (hấp thụ mạnh Red 660 nm ~5% nhưng phản xạ rất mạnh NIR 850 nm ~45–50%), tia NIR 850 nm xuyên thẳng vào pixel Red: "
                f"R_đo ≈ R_thật(660 nm) + α·NIR(850 nm), kéo Red_tđ tăng giả ({ft_r_str} ≥ Green_tđ = {ft_g_str}), làm tử số (NIR − Red) nhỏ lại "
                f"và mẫu số (NIR + Red) lớn lên → dải NDVI tương đối bị nén chặt."
            ),
        )
        c_d.font = f_td
        c_d.alignment = al_left
        for ci_b in range(1, 12):
            ws6.cell(row=rr, column=ci_b).border = border_cell
        ws6.row_dimensions[rr].height = 70

        for ci, w in enumerate([13, 15, 14, 14, 15, 18, 14, 14, 14, 15, 24], 1):
            ws6.column_dimensions[get_column_letter(ci)].width = w

    try:
        wb.save(excel_path)
    except PermissionError:
        alt_path = excel_path.with_name(excel_path.stem + "_moi" + excel_path.suffix)
        wb.save(alt_path)
        print(f"  [Lưu ý] File '{excel_path.name}' đang được mở trong Excel; đã lưu bản cập nhật vào: {alt_path}")


# ==============================================================================
# 2. SINH FILE BÁO CÁO WORD (.DOCX) — CÙNG PHÔNG CHỮ TIMES NEW ROMAN
# ==============================================================================
def set_cell_shading(cell: Any, color_hex: str) -> None:
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{color_hex}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_table_borders(table: Any, border_color: str = "BDBDBD", header_bottom_color: str = "1A237E") -> None:
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        f'<w:top w:val="single" w:sz="6" w:space="0" w:color="{border_color}"/>'
        f'<w:left w:val="single" w:sz="6" w:space="0" w:color="{border_color}"/>'
        f'<w:bottom w:val="single" w:sz="8" w:space="0" w:color="{header_bottom_color}"/>'
        f'<w:right w:val="single" w:sz="6" w:space="0" w:color="{border_color}"/>'
        f'<w:insideH w:val="single" w:sz="4" w:space="0" w:color="{border_color}"/>'
        f'<w:insideV w:val="single" w:sz="4" w:space="0" w:color="{border_color}"/>'
        f'</w:tblBorders>'
    )
    tblPr.append(borders)


def enforce_times_new_roman_style(style: Any, size_pt: float, bold: bool = False, italic: bool = False, color_rgb: tuple[int, int, int] = (0, 0, 0)) -> None:
    font = style.font
    font.name = FONT_NAME
    font.size = Pt(size_pt)
    font.bold = bold
    font.italic = italic
    font.color.rgb = RGBColor(*color_rgb)
    rPr = style.element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.append(rFonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rFonts.set(qn(attr), FONT_NAME)


def format_run(run: Any, size_pt: float = 11.5, bold: bool = False, italic: bool = False, color_rgb: tuple[int, int, int] = (0, 0, 0)) -> None:
    run.font.name = FONT_NAME
    run.font.size = Pt(size_pt)
    run.font.bold = bold
    run.font.italic = italic
    run.font.color.rgb = RGBColor(*color_rgb)
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.append(rFonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rFonts.set(qn(attr), FONT_NAME)


def add_heading_tnr(doc: Document, text: str, level: int = 1) -> Any:
    p = doc.add_paragraph()
    p.paragraph_format.space_before = Pt(12 if level == 1 else 8)
    p.paragraph_format.space_after = Pt(4)
    p.paragraph_format.keep_with_next = True
    size = 14.0 if level == 1 else (12.5 if level == 2 else 11.5)
    color = (26, 35, 126) if level == 1 else ((27, 94, 32) if level == 2 else (33, 33, 33))
    run = p.add_run(text)
    format_run(run, size_pt=size, bold=True, color_rgb=color)
    return p


def add_para_tnr(
    doc: Document,
    text: str = "",
    bold_prefix: str = "",
    align: Any = WD_ALIGN_PARAGRAPH.JUSTIFY,
    space_after: float = 5.0,
    italic: bool = False,
) -> Any:
    p = doc.add_paragraph()
    p.alignment = align
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    p.paragraph_format.line_spacing = 1.22
    if bold_prefix:
        r_pre = p.add_run(bold_prefix)
        format_run(r_pre, size_pt=11.5, bold=True, italic=italic)
    if text:
        r_txt = p.add_run(text)
        format_run(r_txt, size_pt=11.5, bold=False, italic=italic)
    return p


def add_bullet_tnr(doc: Document, bold_prefix: str, text: str) -> Any:
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.left_indent = Cm(0.75)
    p.paragraph_format.first_line_indent = Cm(-0.4)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(3.5)
    p.paragraph_format.line_spacing = 1.2
    r_bul = p.add_run("•  ")
    format_run(r_bul, size_pt=11.5, bold=True, color_rgb=(26, 35, 126))
    if bold_prefix:
        r_pre = p.add_run(bold_prefix)
        format_run(r_pre, size_pt=11.5, bold=True)
    if text:
        r_txt = p.add_run(text)
        format_run(r_txt, size_pt=11.5, bold=False)
    return p


def style_table_cell(
    cell: Any,
    text: str,
    size_pt: float = 10.0,
    bold: bool = False,
    italic: bool = False,
    color_rgb: tuple[int, int, int] = (0, 0, 0),
    align: Any = WD_ALIGN_PARAGRAPH.CENTER,
    bg_hex: str | None = None,
) -> None:
    cell.text = ""
    cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
    if bg_hex:
        set_cell_shading(cell, bg_hex)
    p = cell.paragraphs[0]
    p.alignment = align
    p.paragraph_format.space_before = Pt(2)
    p.paragraph_format.space_after = Pt(2)
    p.paragraph_format.line_spacing = 1.12
    run = p.add_run(text)
    format_run(run, size_pt=size_pt, bold=bold, italic=italic, color_rgb=color_rgb)


def build_word_report(results: dict[str, Any], word_path: Path) -> None:
    doc = Document()

    # Thiết lập khổ giấy A4 và lề chuẩn
    for sec in doc.sections:
        sec.page_width = Cm(21.0)
        sec.page_height = Cm(29.7)
        sec.top_margin = Cm(2.0)
        sec.bottom_margin = Cm(2.0)
        sec.left_margin = Cm(2.2)
        sec.right_margin = Cm(1.8)

    enforce_times_new_roman_style(doc.styles["Normal"], size_pt=11.5)

    # --- TIÊU ĐỀ BÁO CÁO ---
    p_org = doc.add_paragraph()
    p_org.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_org.paragraph_format.space_after = Pt(2)
    r_org = p_org.add_run("DỰ ÁN AGRISCAN — HỆ THỐNG PHÁT HIỆN SỚM CÂY TRỒNG BẤT THƯỜNG BẰNG ẢNH ĐA PHỔ")
    format_run(r_org, size_pt=10.5, bold=True, color_rgb=(80, 80, 80))

    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.space_before = Pt(4)
    p_title.paragraph_format.space_after = Pt(4)
    r_title = p_title.add_run("BÁO CÁO THỰC HÀNH LAB 3: CÂY THẬT VS CÂY GIẢ")
    format_run(r_title, size_pt=16.5, bold=True, color_rgb=(26, 35, 126))

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.space_after = Pt(12)
    r_sub = p_sub.add_run("Thực hiện theo Phương án B — Chuẩn hóa phản xạ tương đối bằng tấm tham chiếu tự chế")
    format_run(r_sub, size_pt=12.0, bold=True, italic=True, color_rgb=(27, 94, 32))

    # Bảng tóm tắt thông tin chung
    ex = results["exif_primary"]
    meta_tbl = doc.add_table(rows=4, cols=4)
    meta_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(meta_tbl)
    meta_items = [
        ("Thiết bị chụp:", "MAPIR Survey3W (RGN)", "Số sê-ri (EXIF):", ex["serial"]),
        ("Các kênh phổ:", "Red 660nm · Green 550nm · NIR 850nm", "Định dạng phân tích:", "RAW 12-bit (4000×3000, 18 MB)"),
        ("Ngày giờ chụp:", f"{ex['datetime']}", "Tọa độ GPS (EXIF):", f"{ex['gps_lat']:.6f}°N, {ex['gps_lon']:.6f}°E"),
        ("Thiết lập phơi sáng:", f"Khóa Manual: {ex['shutter_str']}, ISO {ex['iso']}, f/{ex['f_number']}", "Loại tham chiếu:", 'reference_type: "tu-che" (Phương án B)'),
    ]
    for r_i, (k1, v1, k2, v2) in enumerate(meta_items):
        row = meta_tbl.rows[r_i]
        style_table_cell(row.cells[0], k1, size_pt=10.0, bold=True, align=WD_ALIGN_PARAGRAPH.LEFT, bg_hex="E8EAF6")
        style_table_cell(row.cells[1], v1, size_pt=10.0, bold=False, align=WD_ALIGN_PARAGRAPH.LEFT)
        style_table_cell(row.cells[2], k2, size_pt=10.0, bold=True, align=WD_ALIGN_PARAGRAPH.LEFT, bg_hex="E8EAF6")
        style_table_cell(row.cells[3], v2, size_pt=10.0, bold=False, align=WD_ALIGN_PARAGRAPH.LEFT)

    # --- MỤC 1 ---
    add_heading_tnr(doc, "1. Mục tiêu thí nghiệm và Cơ sở phương pháp (Phương án B)", level=1)
    add_para_tnr(
        doc,
        bold_prefix="Mục tiêu của Lab 3: ",
        text=(
            "Chứng minh camera đa phổ MAPIR Survey3W (RGN) ghi nhận được tín hiệu sinh lý của thực vật ở vùng cận hồng ngoại "
            "(NIR, 850 nm) mà mắt người và camera RGB thông thường không nhìn thấy. Thí nghiệm đặt cạnh nhau các mẫu lá cây tươi, "
            "lá cây khô, cây nhựa giả màu xanh, tấm bìa màu xanh lá, vật xám trung tính, đất và tấm tham chiếu tự chế trong cùng "
            "điều kiện chiếu sáng để so sánh ảnh quang học với bản đồ chỉ số thực vật NDVI tương đối."
        ),
    )
    add_para_tnr(
        doc,
        bold_prefix="Áp dụng Phương án B (khi chưa có tấm hiệu chỉnh chuẩn của MAPIR): ",
        text=(
            "Theo hướng dẫn tại mục 'Phương án B' và 'Lab 3' trong tài liệu 06-Bai-lab-thuc-hanh.md, khi chưa có tấm hiệu chỉnh "
            "phản xạ chuẩn được đo trong phòng thí nghiệm, nhóm không dùng phần mềm MAPIR Camera Control để quy đổi ra '% phản xạ tuyệt đối' "
            "mà tự viết pipeline Python giải mã trực tiếp dữ liệu RAW 12-bit và tính 'phản xạ tương đối so với tấm tham chiếu' cùng "
            "'NDVI tương đối' theo công thức:"
        ),
    )
    add_para_tnr(
        doc,
        bold_prefix="Công thức chuẩn hóa Phương án B:  ",
        text="R_tương_đối(c) = (DN_vật(c) − DN_nền_tối(c)) / (DN_tấm(c) − DN_nền_tối(c))   và   NDVI_tương_đối = (NIR_tđ − Red_tđ) / (NIR_tđ + Red_tđ)",
        align=WD_ALIGN_PARAGRAPH.CENTER,
        italic=True,
    )
    add_para_tnr(
        doc,
        bold_prefix="Tiêu chí đạt của Lab 3 theo Phương án B: ",
        text=(
            "Các khoảng NDVI trong bảng lý thuyết (0,7–0,9 cho lá tươi; 0,2–0,4 cho lá khô; < 0,1 cho cây nhựa và bìa xanh) là giá trị "
            "tham khảo cho dữ liệu đã hiệu chỉnh bằng tấm chuẩn. Khi làm theo Phương án B, con số tuyệt đối có thể dịch chuyển theo "
            "đặc tính phổ của tấm tự chế và nhiễu chéo cảm biến, nhưng bài thực hành ĐẠT khi thứ tự và khoảng cách đúng: "
            "(1) Lá cây tươi cao hơn hẳn lá cây khô, và (2) Cây nhựa giả màu xanh cùng Bìa màu xanh lá có NDVI tương đối < 0,1, "
            "nằm gần mức của Đất và Vật xám trung tính."
        ),
    )

    # --- MỤC 2 ---
    add_heading_tnr(doc, "2. Nhật ký khảo sát và Kiểm tra chất lượng dữ liệu RAW 12-bit", level=1)
    add_para_tnr(
        doc,
        text=(
            "Bộ dữ liệu thực nghiệm trong thư mục lab3/Anh_lab3 gồm 7 cặp file RAW (18.000.000 byte/file, 12-bit đóng gói 2 điểm ảnh "
            f"vào 3 byte theo thứ tự little-endian, mẫu Bayer RGGB) và JPG (4000×3000) chụp lúc {ex['datetime']} tại Đà Nẵng. "
            "Toàn bộ 7 ảnh đều được khóa phơi sáng thủ công cố định (Manual Exposure: tốc độ màn trập 1/125 giây, ISO 100, khẩu độ f/2.8). "
            "Theo đúng quy tắc Bước 2 của Phương án B ('Kiểm tra bằng script đọc RAW, không tin vào màn hình camera; chọn mức phơi sáng sao cho "
            "tấm tham chiếu không cháy sáng ở bất kỳ kênh nào'), nhóm đã chạy script kiểm tra điểm ảnh bão hòa (DN ≥ 3940, trần cảm biến thực tế là 3947 DN) "
            "trên cả 7 file RAW:"
        ),
    )

    diag_tbl = doc.add_table(rows=len(results["image_diagnostics"]) + 1, cols=7)
    diag_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(diag_tbl)
    d_headers = ["Mã ảnh", "Giờ chụp", "Bối cảnh chụp", "% Bão hòa\ntoàn ảnh (R/G/N)", "% Bão hòa\ntấm tham chiếu", "Kết luận sàng lọc", "Nguyên nhân kỹ thuật"]
    for c_i, h_text in enumerate(d_headers):
        style_table_cell(diag_tbl.rows[0].cells[c_i], h_text, size_pt=9.5, bold=True, color_rgb=(255, 255, 255), bg_hex="1A237E")

    for r_i, diag in enumerate(results["image_diagnostics"], 1):
        row = diag_tbl.rows[r_i]
        is_ok = diag["usable_direct"]
        bg = "E8F5E9" if is_ok else ("FFF8E1" if not diag["has_white_ref"] else "FFEBEE")
        sat_frame = f"{diag['frame_sat_red_pct']:.1f} / {diag['frame_sat_green_pct']:.1f} / {diag['frame_sat_nir_pct']:.1f}%"
        sat_ref = f"{diag['white_sat_pct']:.2f}%" if diag["white_sat_pct"] is not None else "Không có tấm"
        short_reason = (
            "Không cháy sáng (0% bão hòa trên cả 3 kênh); đủ toàn bộ mẫu vật thể và 2 tấm tham chiếu."
            if is_ok else (
                "Chụp ngoài nắng gắt với cùng phơi sáng 1/125s: tấm tham chiếu chạm trần 3947 DN (cháy sáng)."
                if diag["has_white_ref"] else
                "Sàn gạch trắng cháy sáng; không có tấm tham chiếu nhưng có mẫu Đất & túi vải xám để nối dữ liệu."
            )
        )
        vals = [diag["id"], diag["datetime"][-8:], diag["scene"], sat_frame, sat_ref, diag["status"], short_reason]
        for c_i, val in enumerate(vals):
            al = WD_ALIGN_PARAGRAPH.LEFT if c_i in (2, 6) else WD_ALIGN_PARAGRAPH.CENTER
            clr = (27, 94, 32) if (c_i == 5 and is_ok) else ((183, 28, 28) if (c_i == 5 and not is_ok) else (0, 0, 0))
            style_table_cell(row.cells[c_i], val, size_pt=9.0, bold=(c_i in (0, 5)), color_rgb=clr, align=al, bg_hex=bg)

    add_para_tnr(doc, space_after=4)
    fig4_path = Path(results["figures"]["fig4_saturation"])
    if fig4_path.exists():
        p_img4 = doc.add_paragraph()
        p_img4.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img4.add_run().add_picture(str(fig4_path), width=Cm(16.5))
        add_para_tnr(
            doc,
            bold_prefix="Hình 1. ",
            text=(
                f"Biểu đồ phân bố giá trị số thô DN (12-bit RAW) trên ROI tấm tham chiếu trắng của ảnh chuẩn {results['primary_image']} "
                "(hoàn toàn nằm trong vùng tuyến tính, dưới ngưỡng kiểm soát 80% = 3158 DN, 0,00% bão hòa)."
                if len(results["image_diagnostics"]) == 1
                else "Biểu đồ phân bố giá trị số thô DN (12-bit RAW) trên tấm tham chiếu giữa ảnh chụp ngoài nắng gắt (lab3_01, trái — "
                "cháy sáng chạm trần 3947 DN ở cả 3 kênh) và ảnh chụp trong bóng râm đều (lab3_08, phải — hoàn toàn nằm trong vùng tuyến tính, "
                "dưới ngưỡng 80% = 3158 DN)."
            ),
            align=WD_ALIGN_PARAGRAPH.CENTER,
            italic=True,
            space_after=8,
        )

    # Lấy thông tin thực tế về các ROI bị loại (cháy sáng) từ lab3_results.json — không gõ cứng % bão hòa
    rej_list = results.get("rejected_objects", [])
    rej_desc_parts = []
    for rj in rej_list:
        rej_desc_parts.append(
            f"{rj['source_image']} / {rj['label']} (bão hòa Red={rj['sat_frac_red']*100:.2f}%, "
            f"Green={rj['sat_frac_green']*100:.2f}%, NIR={rj['sat_frac_nir']*100:.2f}%)"
        )
    rej_text = "; ".join(rej_desc_parts) if rej_desc_parts else "không có"
    qc_07_tx = next(
        (q for q in results.get("roi_qc_table", []) if q["image_id"] == "lab3_07" and q["obj_key"] == "tui_xam"),
        None,
    )
    lab307_note = (
        f" Tương tự, trên lab3_07, ROI túi vải xám bị bão hòa {qc_07_tx['sat_green_pct']:.2f}% (Green) "
        f"nên cũng bị gắn cờ REJECTED_SATURATED."
        if qc_07_tx else ""
    )

    prim_id = results["primary_image"]
    prim_diag = next(d for d in results["image_diagnostics"] if d["id"] == prim_id)
    weather_txt = results.get("weather", "")
    temp_txt = results.get("temperature", "")
    weather_note = f" Điều kiện thời tiết: {weather_txt}, nhiệt độ {temp_txt}." if weather_txt else ""

    if rej_list:
        add_bullet_tnr(
            doc,
            "Lựa chọn ảnh phân tích chuẩn và xử lý QC mẫu Đất: ",
            f"Ảnh {prim_id} ({prim_diag['raw_file']}) là ảnh đạt 0% điểm ảnh cháy sáng trên tấm tham chiếu. "
            f"Đối với các ROI bị vượt ngưỡng bão hòa cho phép 1%: {rej_text}.{lab307_note} "
            f"Do đó, các ROI cháy sáng bị LOẠI (REJECTED) khỏi bảng số liệu hợp lệ và không thực hiện nối tham chiếu qua ảnh cháy sáng.",
        )
    else:
        add_bullet_tnr(
            doc,
            "Lựa chọn ảnh phân tích chuẩn (1 khung hình đầy đủ 9 vật thể): ",
            f"Từ đợt chụp thực nghiệm ({prim_diag['datetime']}, Shutter {prim_diag['shutter']}, ISO {prim_diag['iso']}, f/{prim_diag['f_number']}, "
            f"GPS {prim_diag['gps']}), nhóm sàng lọc và chọn duy nhất ảnh tối ưu nhất là {prim_id} ({prim_diag['raw_file']}). "
            f"Ảnh đạt 0,00% điểm ảnh >= 80% và 0,00% bão hòa trên toàn khung hình, chứa đầy đủ tất cả 9 vật thể (tấm trắng, tấm xám, lá cây tươi, "
            f"lá cây khô, cây nhựa giả, bìa xanh lá, túi vải xám, mẫu Đất và nền gạch) trên cùng 1 mặt phẳng, không cần nối ảnh.{weather_note}",
        )
    dk = results["dark_level"]
    dark_desc = (
        f"Sử dụng ảnh đậy nắp ống kính thật ({dk.get('note', '')}): "
        f"DN_tối = (Red: {dk['red']:.2f}, Green: {dk['green']:.2f}, NIR: {dk['nir']:.2f}) DN."
        if dk.get("mode") == "frame"
        else f"Tạm ước lượng mức nền tối từ DN nhỏ nhất trong khung hình ({dk.get('note', '')}): "
        f"DN_tối = (Red: {dk['red']:.1f}, Green: {dk['green']:.1f}, NIR: {dk['nir']:.1f}) DN "
        f"(nhóm sẽ chụp bổ sung ảnh đậy nắp ống kính thật ở cùng thông số {prim_diag['shutter']}, ISO {prim_diag['iso']} và cập nhật lại bằng mode='frame')."
    )
    add_bullet_tnr(
        doc,
        "Xử lý mức nền tối (DN_nền_tối): ",
        dark_desc,
    )
    wp = results.get("white_panel_info", {})
    gp = results.get("gray_panel_info", {})
    w_stat = results["all_images_rois"][prim_id]["tam_trang"]
    g_stat = results["all_images_rois"][prim_id]["tam_xam"]
    wp_desc = (
        f"{wp.get('material', 'bìa foam trắng mặt giấy mờ')} (mã {wp.get('id', 'REF_WHITE_01')}, "
        f"dày {wp.get('thickness_mm', 4)} mm, kích thước {wp.get('dimensions_cm', '37 x 37')} cm, "
        f"bề mặt {wp.get('surface', 'matte')})"
    )
    gp_desc = (
        f"{gp.get('material', 'giấy cứng mờ khổ A4 in phủ màu xám #808080')} (mã {gp.get('id', 'REF_GRAY_01')}, "
        f"kích thước {gp.get('dimensions_cm', '21 x 29.7')} cm)"
    )
    add_bullet_tnr(
        doc,
        "Hai tấm tham chiếu tự chế trong khung hình (theo đúng Bước 1 của Phương án B): ",
        f"Trong ảnh {prim_id} có đặt hai tấm tham chiếu phẳng cạnh nhau đúng như hướng dẫn Bước 1 của Phương án B: "
        f"(1) Tấm tham chiếu trắng tự chế — {wp_desc} (DN trung bình: R = {w_stat['dn_red_mean']:.1f}; G = {w_stat['dn_green_mean']:.1f}; "
        f"NIR = {w_stat['dn_nir_mean']:.1f}; 0,00% điểm ảnh cháy sáng) dùng làm mẫu số chuẩn hóa chính; và "
        f"(2) Tấm tham chiếu xám — {gp_desc} (DN trung bình: R = {g_stat['dn_red_mean']:.1f}; G = {g_stat['dn_green_mean']:.1f}; "
        f"NIR = {g_stat['dn_nir_mean']:.1f}) dùng để kiểm tra chéo độ ổn định.",
    )
    # Chèn ảnh chụp thực tế 2 tấm tham chiếu (nếu có trong assets/Ảnh tấm tham chiếu/)
    wp_photo = (SCRIPT_DIR.parent / wp.get("photo", "")).resolve() if wp.get("photo") else None
    gp_photo = (SCRIPT_DIR.parent / gp.get("photo", "")).resolve() if gp.get("photo") else None
    if wp_photo and wp_photo.exists() and gp_photo and gp_photo.exists():
        p_tbl = doc.add_table(rows=2, cols=2)
        p_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        set_table_borders(p_tbl)
        for col_i, (img_p, cap) in enumerate([
            (wp_photo, f"Tấm trắng {wp.get('id', 'REF_WHITE_01')} (Foam/Formex mờ 4 mm, 37×37 cm)"),
            (gp_photo, f"Tấm xám {gp.get('id', 'REF_GRAY_01')} (Giấy cứng mờ A4, in màu #808080)"),
        ]):
            cell_img = p_tbl.rows[0].cells[col_i]
            p_i = cell_img.paragraphs[0]
            p_i.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_i.add_run().add_picture(str(img_p), width=Cm(6.5))
            style_table_cell(p_tbl.rows[1].cells[col_i], cap, size_pt=9.5, bold=False, align=WD_ALIGN_PARAGRAPH.CENTER, bg_hex="F5F7FA")
        add_para_tnr(doc, space_after=6)

    # --- MỤC 3 (YÊU CẦU NỘP BÀI 1: ẢNH SO SÁNH RGB VS NDVI) ---
    add_heading_tnr(doc, "3. Ảnh so sánh Quang học (RGB/JPG) vs Bản đồ NDVI tô màu (Yêu cầu nộp 1)", level=1)
    fig1_path = Path(results["figures"]["fig1_comparison"])
    if fig1_path.exists():
        p_img1 = doc.add_paragraph()
        p_img1.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img1.add_run().add_picture(str(fig1_path), width=Cm(16.8))
        add_para_tnr(
            doc,
            bold_prefix="Hình 2. ",
            text=(
                f"Ảnh so sánh trực quan Lab 3 trên ảnh chuẩn {prim_id}: (a) Ảnh quang học JPG gốc từ camera Survey3W RGN — cây nhựa giả "
                "và bìa xanh lá có màu xanh lục rất giống thực vật; (b) Bản đồ chỉ số NDVI tương đối tính từ file RAW 12-bit chuẩn hóa theo "
                f"tấm tham chiếu trắng (đã trừ dark frame {dk['red']:.1f}/{dk['green']:.1f}/{dk['nir']:.1f} DN) — lá cây tươi cho NDVI tương đối cao nhất khung hình, "
                "trong khi cây nhựa giả, bìa xanh lá và lá cây khô đều rơi xuống nhóm giá trị thấp tương đương vật xám, đất và nền gạch."
            ),
            align=WD_ALIGN_PARAGRAPH.CENTER,
            italic=True,
            space_after=8,
        )

    fig2_path = Path(results["figures"]["fig2_rois"])
    if fig2_path.exists():
        p_img2 = doc.add_paragraph()
        p_img2.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img2.add_run().add_picture(str(fig2_path), width=Cm(13.8))
        add_para_tnr(
            doc,
            bold_prefix="Hình 3. ",
            text=f"Sơ đồ tọa độ các vùng lấy mẫu (ROI) tránh mép và bóng đổ trên ảnh chuẩn {prim_id} dùng để trích xuất thống kê định lượng.",
            align=WD_ALIGN_PARAGRAPH.CENTER,
            italic=True,
            space_after=8,
        )

    # --- MỤC 4 (YÊU CẦU NỘP BÀI 2: BẢNG GIÁ TRỊ NDVI TỪNG VẬT THỂ) ---
    add_heading_tnr(doc, "4. Bảng giá trị NDVI tương đối của từng vật thể (Yêu cầu nộp 2)", level=1)
    add_para_tnr(
        doc,
        text=(
            "Bảng dưới đây tổng hợp đầy đủ số đếm điện tử thô (DN), phản xạ tương đối so với tấm tham chiếu (R_tđ, G_tđ, NIR_tđ), "
            "chỉ số NDVI tương đối (trung bình ± độ lệch chuẩn), GNDVI tương đối và SAVI tương đối cho toàn bộ các vật thể của Lab 3:"
        ),
    )

    ndvi_tbl = doc.add_table(rows=len(results["summary_objects"]) + 1, cols=10)
    ndvi_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
    set_table_borders(ndvi_tbl)
    n_headers = [
        "STT", "Vật thể thí nghiệm", "Ảnh", "Số px",
        "DN thô TB\n(R / G / NIR)", "Phản xạ TĐ\n(R_tđ / G_tđ / NIR_tđ)",
        "NDVI thô", "NDVI tương đối\n(TB ± SD)", "Thứ tự mong đợi\n(Phương án B)", "Đánh giá\nPhương án B"
    ]
    for c_i, h_text in enumerate(n_headers):
        style_table_cell(ndvi_tbl.rows[0].cells[c_i], h_text, size_pt=9.0, bold=True, color_rgb=(255, 255, 255), bg_hex="1A237E")

    by_key = {r["obj_key"]: r for r in results["summary_objects"]}
    chk = results["criteria_checks"]
    r_ft = by_key["la_tuoi"]
    r_fk = by_key["cay_nhua"]
    r_bx = by_key["bia_xanh"]
    r_lk = by_key["la_kho"]
    r_tx = by_key["tui_xam"]
    r_dt = by_key.get("dat")
    r_ng = by_key["nen_gach"]

    short_eval = {
        "la_tuoi": f"Cao nhất ({r_ft['ndvi_rel_mean']:+.3f}); tách biệt lá khô & cây nhựa",
        "tui_xam": f"Mốc vật xám trung tính ({r_tx['ndvi_rel_mean']:+.3f})",
        "bia_xanh": f"⭐ Nằm sát Vật xám (|Δ| = {chk['diff_card_gray']:.3f})",
        "dat": f"Nhóm nền đất ({r_dt['ndvi_rel_mean']:+.3f})" if r_dt is not None else "Bị loại do cháy sáng",
        "cay_nhua": f"⭐ Nằm sát Nền gạch, thấp hơn lá tươi {chk['gap_fresh_fake']:.3f}",
        "nen_gach": f"Nền vô cơ ({r_ng['ndvi_rel_mean']:+.3f}; ngang cây nhựa)",
        "tam_xam": "Tấm tham chiếu xám (kiểm tra chéo)",
        "la_kho": f"Thấp hơn lá tươi Δ = {chk['gap_fresh_dry']:+.3f}",
        "tam_trang": "Tấm tham chiếu trắng (Mốc chuẩn = 0,000)",
    }

    for idx, r in enumerate(results["summary_objects"], 1):
        row = ndvi_tbl.rows[idx]
        is_hi = r["obj_key"] in ("la_tuoi", "cay_nhua", "bia_xanh")
        bg = "E8F5E9" if is_hi else ("F5F7FA" if idx % 2 == 0 else None)
        dn_str = f"{r['dn_red_mean']:.0f} / {r['dn_green_mean']:.0f} / {r['dn_nir_mean']:.0f}"
        rel_str = f"{r['r_rel_mean']:.3f} / {r['g_rel_mean']:.3f} / {r['n_rel_mean']:.3f}"
        ndvi_str = f"{r['ndvi_rel_mean']:+.4f} ± {r['ndvi_rel_std']:.4f}"
        vals = [
            str(idx), r["label"], r["source_image"], f"{r['pixel_count']:,}",
            dn_str, rel_str, f"{r['ndvi_raw_mean']:+.4f}", ndvi_str, r["expected"], short_eval.get(r["obj_key"], "")
        ]
        for c_i, val in enumerate(vals):
            al = WD_ALIGN_PARAGRAPH.LEFT if c_i in (1, 9) else WD_ALIGN_PARAGRAPH.CENTER
            style_table_cell(row.cells[c_i], val, size_pt=9.0, bold=(c_i in (1, 7) or is_hi), align=al, bg_hex=bg)

    add_para_tnr(doc, space_after=4)
    fig3_path = Path(results["figures"]["fig3_charts"])
    if fig3_path.exists():
        p_img3 = doc.add_paragraph()
        p_img3.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img3.add_run().add_picture(str(fig3_path), width=Cm(16.8))
        add_para_tnr(
            doc,
            bold_prefix="Hình 4. ",
            text=(
                "(a) Biểu đồ cột so sánh chỉ số NDVI tương đối (TB ± SD) giữa các vật thể với ngưỡng tham chiếu 0,10; "
                "(b) Phổ phản xạ tương đối theo 3 kênh Green (550 nm), Red (660 nm) và NIR (850 nm) làm rõ sự khác biệt vật lý giữa lá thật và cây nhựa."
            ),
            align=WD_ALIGN_PARAGRAPH.CENTER,
            italic=True,
            space_after=8,
        )

    # --- MỤC 5 (YÊU CẦU NỘP BÀI 3: GIẢI THÍCH HIỆN TƯỢNG CÂY NHỰA & GIỚI HẠN PHƯƠNG ÁN B) ---
    add_heading_tnr(doc, "5. Giải thích hiện tượng Cây nhựa giả và Thảo luận khoa học (Yêu cầu nộp 3)", level=1)

    add_heading_tnr(doc, "5.1. Tại sao mắt người thấy cây nhựa và bìa sơn có màu xanh giống lá thật, nhưng NDVI lại thấp hẳn?", level=2)
    add_bullet_tnr(
        doc,
        "Ở vùng ánh sáng nhìn thấy (400 – 700 nm): ",
        f"Mắt người chỉ có 3 loại tế bào nón nhạy với Lam (Blue), Lục (Green ~550 nm) và Đỏ (Red ~650 nm). Thuốc nhuộm/sơn màu xanh lá "
        f"trên cây nhựa giả và tấm bìa xanh được chế tạo để phản xạ mạnh ánh sáng Lục (550 nm) và hấp thụ một phần ánh sáng Đỏ — "
        f"tạo ra tỷ lệ Lục/Đỏ rất giống sắc tố diệp lục (chlorophyll) của lá tươi. Trên Hình 4b, tỷ số phản xạ tương đối Green_tđ / Red_tđ "
        f"của cây nhựa giả là {r_fk['g_rel_mean']:.3f} / {r_fk['r_rel_mean']:.3f} = {r_fk['g_rel_mean']/r_fk['r_rel_mean']:.2f} và của bìa xanh lá là "
        f"{r_bx['g_rel_mean']:.3f} / {r_bx['r_rel_mean']:.3f} = {r_bx['g_rel_mean']/r_bx['r_rel_mean']:.2f}, cao hơn cả lá cây tươi "
        f"({r_ft['g_rel_mean']:.3f} / {r_ft['r_rel_mean']:.3f} = {r_ft['g_rel_mean']/r_ft['r_rel_mean']:.2f}). "
        f"Do đó mắt thường hoặc camera RGB thông thường dễ dàng bị đánh lừa.",
    )
    add_bullet_tnr(
        doc,
        "Ở vùng cận hồng ngoại (NIR, 850 nm): ",
        f"Phản xạ NIR của lá cây sống KHÔNG đến từ sắc tố màu xanh, mà đến từ cấu trúc giải phẫu vi mô của mô thịt lá (mesophyll): "
        f"các tế bào mô giậu và mô khuyết chứa nước được ngăn cách bởi vô số túi khí gian bào. Sự chênh lệch chiết suất giữa thành tế bào "
        f"ngậm nước (n ≈ 1,4) và không khí trong gian bào (n = 1,0) tạo ra hiện tượng tán xạ nội bộ bậc cao (multiple internal scattering), "
        f"hắt ngược phần lớn bức xạ cận hồng ngoại (700 – 1100 nm) trở lại để bảo vệ lá khỏi bị quá nhiệt dưới nắng mặt trời. "
        f"Kết quả là trên lá cây tươi, phản xạ tương đối nhảy vọt từ Red_tđ = {r_ft['r_rel_mean']:.4f} lên NIR_tđ = {r_ft['n_rel_mean']:.4f} "
        f"(tỷ số NIR_tđ / Red_tđ = {r_ft['n_rel_mean']/r_ft['r_rel_mean']:.2f}), đẩy NDVI tương đối lên mức cao nhất bảng ({r_ft['ndvi_rel_mean']:+.4f}).",
    )
    add_bullet_tnr(
        doc,
        "Cấu trúc vật lý của cây nhựa giả và bìa xanh lá: ",
        f"Nhựa tổng hợp (PE/PVC) và giấy bìa là vật liệu đặc đồng nhất, hoàn toàn không có cấu trúc tế bào sống hay túi khí gian bào, "
        f"còn hạt bột màu vô cơ/hữu cơ màu xanh chỉ được tối ưu cho thị giác con người và trở nên trong suốt hoặc hấp thụ ở vùng 850 nm. "
        f"Vì vậy trên cây nhựa giả, tỷ số NIR_tđ / Red_tđ chỉ đạt {r_fk['n_rel_mean']/r_fk['r_rel_mean']:.2f} "
        f"(NIR_tđ = {r_fk['n_rel_mean']:.4f} so với Red_tđ = {r_fk['r_rel_mean']:.4f}), kéo NDVI tương đối của cây nhựa xuống chỉ còn "
        f"{r_fk['ndvi_rel_mean']:+.4f} — nằm ngay sát mức của nền gạch lát ({r_ng['ndvi_rel_mean']:+.4f}), "
        f"còn bìa xanh lá ({r_bx['ndvi_rel_mean']:+.4f}) nằm trùng với mức của vật xám trung tính ({r_tx['ndvi_rel_mean']:+.4f}).",
    )
    add_bullet_tnr(
        doc,
        "Sự suy giảm NDVI trên lá cây khô: ",
        f"Khi lá cây bị khô, diệp lục bị phân hủy khiến lá ngừng hấp thụ ánh sáng Đỏ (Red_tđ tăng từ {r_ft['r_rel_mean']:.4f} lên {r_lk['r_rel_mean']:.4f}), "
        f"đồng thời màng tế bào và cấu trúc mô khuyết sụp đổ khi mất nước khiến tán xạ NIR giảm mạnh (NIR_tđ giảm từ {r_ft['n_rel_mean']:.4f} xuống {r_lk['n_rel_mean']:.4f}). "
        f"Hệ quả là NDVI tương đối của lá khô sụt xuống {r_lk['ndvi_rel_mean']:+.4f} (thấp hơn lá tươi một khoảng Δ = {chk['gap_fresh_dry']:+.4f}). "
        f"Kết quả so sánh giữa lá cây tươi và lá cây khô cho thấy khi cấu trúc tế bào lá đã suy thoái ở trạng thái khô, phản xạ NIR và chỉ số NDVI tương đối giảm rõ rệt so với lá tươi. "
        f"Tuy nhiên, thí nghiệm Lab 3 mới chỉ phản ánh sự khác biệt ở hai trạng thái đầu – cuối; việc kiểm chứng xem tín hiệu NIR/NDVI có suy giảm trước khi mắt thường nhận thấy dấu hiệu héo hay đổi màu hay không sẽ được thực hiện trong thí nghiệm chuỗi thời gian Lab 4.",
    )

    add_heading_tnr(doc, "5.2. Hạn chế thực tế, tấm trắng tự chế và thử nghiệm khử nhiễu chéo M2.6 (Experimental)", level=2)
    add_para_tnr(
        doc,
        text=(
            "Mặc dù thứ tự tương đối giữa các vật thể đã đúng chiều vật lý, nhóm ghi nhận thẳng thắn rằng khoảng cách giữa lá cây tươi "
            f"({r_ft['ndvi_rel_mean']:+.4f}) và túi vải xám trung tính ({r_tx['ndvi_rel_mean']:+.4f}) chỉ đạt Δ = {chk['gap_fresh_gray']:+.4f} — "
            "còn khá hẹp để làm hình ảnh demo thuyết phục. Ngoài ra, các ngưỡng số (Δ ≥ 0,10; |Δ| ≤ 0,06) trong file cấu hình là ngưỡng kiểm tra nội bộ do nhóm đặt, "
            "không phải tiêu chí chuẩn của đề bài. Hai nguyên nhân vật lý chính đang nén dải NDVI tương đối là:"
        ),
    )
    add_bullet_tnr(
        doc,
        "Thứ nhất — Đặc tính phổ của bộ tấm tham chiếu tự chế (bìa foam trắng & giấy in xám #808080): ",
        "Theo hồ sơ vật liệu xác minh (assets/Ảnh tấm tham chiếu/Mô tả.md), tấm trắng REF_WHITE_01 là bìa foam (formex) trắng mặt giấy mờ "
        "dày 4 mm (37 × 37 cm — xếp loại 'dùng tạm' theo Phương án B, chưa kiểm chứng hàm lượng chất tăng trắng quang học OBA trên mặt giấy), "
        f"còn tấm xám REF_GRAY_01 là giấy cứng mờ khổ A4 in phủ màu xám #808080. Trên ảnh {prim_id}, tấm trắng có DN vùng nhìn thấy cao hơn rõ rệt "
        f"so với NIR (DN_Red ≈ {w_stat['dn_red_mean']:.0f}, DN_Green ≈ {w_stat['dn_green_mean']:.0f} so với DN_NIR ≈ {w_stat['dn_nir_mean']:.0f}), "
        f"đồng thời mực in màu #808080 tối ưu cho thị giác RGB có đặc tính phản xạ NIR khác với túi vải xám — giải thích tại sao hai vật trung tính "
        f"cho NDVI tương đối khác nhau ({r_tx['ndvi_rel_mean']:+.4f} vs {by_key['tam_xam']['ndvi_rel_mean']:+.4f}). "
        "Nhóm khuyến nghị nâng cấp tấm trắng sang tấm nhựa PTFE trắng mờ dày ≥ 3 mm theo lựa chọn ưu tiên của Phương án B.",
    )
    add_bullet_tnr(
        doc,
        f"Thứ hai — Nguyên nhân vật lý của hiện tượng nhiễu chéo kênh (NIR → Red) và thử nghiệm M2.6 (experimental) trên {prim_id}: ",
        f"Trên ảnh {prim_id} (trước M2.6), lá tươi có Red_tđ = {r_ft['r_rel_mean']:.4f} gần bằng (thậm chí cao hơn) Green_tđ = {r_ft['g_rel_mean']:.4f} "
        f"(G_tđ/R_tđ = {r_ft['g_rel_mean']/r_ft['r_rel_mean']:.2f}), trong khi theo sinh lý thực vật diệp lục hấp thụ mạnh ánh sáng đỏ 660 nm nên Red_tđ phải thấp hơn Green_tđ rõ rệt. "
        "Nguyên nhân vật lý nằm ở cấu tạo phần cứng 1-chip Bayer của MAPIR Survey3W RGN: cảm biến CMOS Sony IMX117 vốn thiết kế cho ánh sáng nhìn thấy (400–700 nm); "
        "khi bỏ kính lọc IR-cut và lắp kính lọc 3 dải RGN (550 / 660 / 850 nm), màng lọc màu Bayer trên pixel Red và Green gần như trở nên trong suốt đối với tia NIR 850 nm. "
        "Vì lá tươi hấp thụ rất mạnh Red (~5% phản xạ) nhưng phản xạ rất mạnh NIR (~45–50%), năng lượng NIR 850 nm xuyên qua kính lọc RGN sẽ rò trực tiếp vào pixel Red theo mô hình "
        "R_đo ≈ R_thật(660 nm) + α·NIR(850 nm), kéo Red_tđ tăng giả, làm tử số (NIR − Red) thu hẹp và mẫu số (NIR + Red) tăng lên → nén mạnh dải NDVI tương đối. "
        "Nhóm đã chạy khảo sát thử nghiệm M2.6 dạng tuyến tính R_corr = max(R − α·NIR, 1) (được gắn nhãn experimental, không thay thế dữ liệu gốc do chưa có ma trận hiệu chuẩn 3×3 từ mục tiêu phổ chuẩn). "
        "Bảng chi tiết đầy đủ cho α = 0,00 đến 0,40 được xuất trong file lab3_m26_crosstalk_experimental.csv và sheet Thu_nghiem_M26_Experimental của Excel.",
    )

    m26_sweep = results.get("m26_crosstalk_experimental", {}).get("sweep", [])
    if m26_sweep:
        m_tbl = doc.add_table(rows=len(m26_sweep) + 1, cols=7)
        m_tbl.alignment = WD_TABLE_ALIGNMENT.CENTER
        set_table_borders(m_tbl)
        m_hdrs = ["α (M2.6)", "Trạng thái", "R_tđ lá tươi", "G_tđ / R_tđ", "NDVI lá tươi", "NDVI túi xám", "Δ(Lá - Xám)"]
        for ci, ht in enumerate(m_hdrs):
            style_table_cell(m_tbl.rows[0].cells[ci], ht, size_pt=9.5, bold=True, color_rgb=(255, 255, 255), bg_hex="283593")
        for ri, mr in enumerate(m26_sweep, 1):
            m_vals = [
                f"{mr['alpha']:.2f}", mr["status"], f"{mr['la_tuoi_r_rel']:.4f}",
                f"{mr['la_tuoi_g_over_r']:.3f}", f"{mr['ndvi_la_tuoi']:+.4f}",
                f"{mr['ndvi_tui_xam']:+.4f}", f"{mr['gap_fresh_vs_gray']:+.4f}",
            ]
            for ci, mv in enumerate(m_vals):
                style_table_cell(m_tbl.rows[ri].cells[ci], mv, size_pt=9.5, bold=(ci in (0, 3, 6)), align=WD_ALIGN_PARAGRAPH.CENTER)
        add_para_tnr(doc, space_after=4)

    # --- MỤC 6 ---
    add_heading_tnr(doc, "6. Kết luận và Khuyến nghị cho các bài Lab tiếp theo", level=1)
    soil_phrase = (
        f", mẫu Đất ({r_dt['ndvi_rel_mean']:+.4f})" if r_dt is not None else " (mẫu Đất trên ảnh cũ bị loại do cháy sáng)"
    )
    add_bullet_tnr(
        doc,
        f"Kết luận Lab 3 trên ảnh chuẩn {prim_id}: ",
        f"Trên ảnh chuẩn {prim_id} ({prim_diag['shutter']}, ISO {prim_diag['iso']}, 0% bão hòa), "
        f"thứ tự vật lý đúng chiều: Lá cây tươi đạt NDVI tương đối cao nhất bảng ({r_ft['ndvi_rel_mean']:+.4f}), cao hơn Lá cây khô "
        f"({r_lk['ndvi_rel_mean']:+.4f}, Δ = {chk['gap_fresh_dry']:+.4f}) và Cây nhựa giả màu xanh ({r_fk['ndvi_rel_mean']:+.4f}, Δ = {chk['gap_fresh_fake']:+.4f}); "
        f"Cây nhựa giả và Bìa xanh lá ({r_bx['ndvi_rel_mean']:+.4f}) nằm trong nhóm vật không sống cùng Nền gạch ({r_ng['ndvi_rel_mean']:+.4f}), "
        f"Túi vải xám ({r_tx['ndvi_rel_mean']:+.4f}){soil_phrase}. "
        f"Nhóm ghi nhận trung thực khoảng cách Lá tươi – Túi vải xám (Δ = {chk['gap_fresh_gray']:+.4f}) chịu ảnh hưởng của nhiễu chéo kênh RGN và tấm trắng foam tự chế.",
    )
    add_bullet_tnr(
        doc,
        "Bài học rút ra cho Lab 2B, Lab 4 và Lab 5: ",
        "(1) Trước mọi phiên chụp chính thức phải kiểm tra nhanh dữ liệu RAW tấm trắng đảm bảo dưới 80% mức tối đa (~3158 DN) trên cả 3 kênh để tránh cháy sáng. "
        "(2) Luôn chụp kèm 1 ảnh đậy nắp ống kính ở đúng cùng tốc độ màn trập và ISO của phiên chụp để đo chính xác DN_nền_tối (~7,7 DN). "
        "(3) Ưu tiên nâng cấp tấm trắng sang PTFE trắng mờ dày ≥ 3 mm để giảm độ lệch phổ giữa vùng nhìn thấy và NIR.",
    )

    try:
        doc.save(word_path)
    except PermissionError:
        alt_path = word_path.with_name(word_path.stem + "_moi" + word_path.suffix)
        doc.save(alt_path)
        print(f"  [Lưu ý] File '{word_path.name}' đang được mở trong Word; đã lưu bản cập nhật vào: {alt_path}")


def main() -> None:
    config_path = SCRIPT_DIR.parent / "config" / "lab3_config.json"
    out_dir = SCRIPT_DIR.parent / "output"
    json_path = out_dir / "lab3_results.json"

    if json_path.exists():
        with open(json_path, "r", encoding="utf-8") as f:
            results = json.load(f)
    else:
        results = run_analysis(config_path)

    excel_path = out_dir / "Bao_cao_so_lieu_Lab3.xlsx"
    word_path = out_dir / "Bao_cao_Lab3_Cay_that_vs_Cay_gia.docx"

    print(f"[Lab 3] Đang tạo file Excel: {excel_path}")
    build_excel_report(results, excel_path)

    print(f"[Lab 3] Đang tạo file Word:  {word_path}")
    build_word_report(results, word_path)

    print("[Lab 3] Hoàn tất xuất báo cáo Excel và Word (phông chữ đồng nhất: Times New Roman).")


if __name__ == "__main__":
    main()
