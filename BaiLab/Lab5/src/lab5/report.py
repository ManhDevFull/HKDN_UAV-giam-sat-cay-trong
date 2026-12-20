"""Xuất báo cáo Excel (Bao_cao_so_lieu_Lab5.xlsx) và Word (Bao_cao_Lab5_Mini_Survey.docx) chuẩn Times New Roman."""
from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, Optional

import openpyxl
from openpyxl.styles import Alignment, Border, Font as XLFont, PatternFill, Side
import yaml
from docx import Document
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.shared import Cm, Pt, RGBColor

from lab5.odm_helper import parse_odm_stats


def _load_json_if_exists(p: Path) -> Optional[Dict[str, Any]]:
    if not p.exists():
        return None
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def build_lab5_excel(
    root: Path,
    plan: Dict[str, Any],
    gcp_eval: Dict[str, Any],
    data_dir: str = "data",
    output_dir: str = "outputs",
) -> Path:
    """Sinh file Excel tổng hợp Lab 5 (6 sheet: Kế hoạch lưới, Nhật ký, QC ảnh, Chuẩn hóa, Sai số GCP, NDVI)."""
    data_root = root / data_dir
    out_root = root / output_dir
    rep_dir = out_root / "reports"
    rep_dir.mkdir(parents=True, exist_ok=True)
    out_xlsx = rep_dir / "Bao_cao_so_lieu_Lab5.xlsx"

    val = _load_json_if_exists(out_root / "qc" / "validation.json") or {}
    cal = _load_json_if_exists(out_root / "qc" / "calibration_summary.json") or {}
    ndvi = _load_json_if_exists(out_root / "ndvi" / "ndvi_stats.json") or {}
    field_log_path = data_root / "metadata" / "field_log.yaml"
    flog = yaml.safe_load(field_log_path.read_text(encoding="utf-8")) if field_log_path.exists() else {}

    wb = openpyxl.Workbook()
    hdr_font = XLFont(name="Times New Roman", size=11, bold=True, color="FFFFFF")
    hdr_fill = PatternFill("solid", fgColor="1F4E78")
    norm_font = XLFont(name="Times New Roman", size=11)
    bold_font = XLFont(name="Times New Roman", size=11, bold=True)
    thin = Side(style="thin", color="BFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    # Sheet 1: Ke_hoach_Luoi_Di_Bo
    ws1 = wb.active
    ws1.title = "1_Ke_hoach_Luoi_Di_Bo"
    ws1.append(["Thông số thiết kế Mini-survey (Survey3W RGN — Gắn sào)", "Giá trị"])
    for ci in (1, 2):
        c = ws1.cell(1, ci)
        c.font, c.fill, c.border = hdr_font, hdr_fill, border
        c.alignment = Alignment(horizontal="center", vertical="center")
    for k, v in plan.items():
        ws1.append([k, v])
        for ci in (1, 2):
            c = ws1.cell(ws1.max_row, ci)
            c.font = bold_font if ci == 1 else norm_font
            c.border = border
    ws1.column_dimensions["A"].width = 36
    ws1.column_dimensions["B"].width = 24

    # Sheet 2: Nhat_ky_Hien_truong
    ws2 = wb.create_sheet("2_Nhat_ky_Hien_truong")
    ws2.append(["Trường nhật ký", "Giá trị thực tế (null = chưa đo)"])
    for ci in (1, 2):
        c = ws2.cell(1, ci)
        c.font, c.fill, c.border = hdr_font, hdr_fill, border
    for k, v in (flog or {}).items():
        ws2.append([k, str(v) if v is not None else "CHƯA CÓ DỮ LIỆU"])
        for ci in (1, 2):
            c = ws2.cell(ws2.max_row, ci)
            c.font = bold_font if ci == 1 else norm_font
            c.border = border
    ws2.column_dimensions["A"].width = 32
    ws2.column_dimensions["B"].width = 64

    # Sheet 3: QC_Anh_Khao_Sat
    ws3 = wb.create_sheet("3_QC_Anh_Khao_Sat")
    headers3 = ["Nhóm", "File RAW", "Thời gian EXIF", "Shutter", "ISO", "GPS Lat", "GPS Lon", "Trạng thái GPS", "P99 Red", "P99 Green", "P99 NIR", "Max >=80%", "Max Bão hòa", "QC"]
    ws3.append(headers3)
    for ci in range(1, len(headers3) + 1):
        c = ws3.cell(1, ci)
        c.font, c.fill, c.border = hdr_font, hdr_fill, border
    all_imgs = [("calibration", x) for x in val.get("calibration_images", [])] + [("survey", x) for x in val.get("survey_images", [])]
    if not all_imgs:
        ws3.append(["CHƯA CÓ ẢNH", "Chưa có file .RAW trong data/calibration/ và data/survey/"])
    else:
        for grp, item in all_imgs:
            ws3.append([
                grp, item["file"], item["datetime"], item["shutter"], item["iso"],
                item["gps_lat"], item["gps_lon"], item["gps_status"],
                item["p99_red"], item["p99_green"], item["p99_nir"],
                item["max_over80_pct"], item["max_clipped_pct"], item["qc"],
            ])
            for ci in range(1, len(headers3) + 1):
                c = ws3.cell(ws3.max_row, ci)
                c.font, c.border = norm_font, border
    for ci in range(1, len(headers3) + 1):
        ws3.column_dimensions[openpyxl.utils.get_column_letter(ci)].width = 16

    # Sheet 4: So_sanh_GCP
    ws4 = wb.create_sheet("4_So_sanh_GCP")
    ws4.append(["Chỉ tiêu sai số GCP", "Giá trị"])
    for ci in (1, 2):
        c = ws4.cell(1, ci)
        c.font, c.fill, c.border = hdr_font, hdr_fill, border
    for k, v in [
        ("Trạng thái đo GCP", gcp_eval.get("status")),
        ("Tổng số điểm GCP cấu hình", gcp_eval.get("count")),
        ("RMSE không GCP (m)", gcp_eval.get("rmse_no_gcp_m") or "CHƯA CÓ DỮ LIỆU"),
        ("RMSE có GCP (m)", gcp_eval.get("rmse_with_gcp_m") or "CHƯA CÓ DỮ LIỆU"),
        ("Mức cải thiện sai số (%)", gcp_eval.get("improvement_pct") or "CHƯA CÓ DỮ LIỆU"),
    ]:
        ws4.append([k, v])
        for ci in (1, 2):
            ws4.cell(ws4.max_row, ci).font = norm_font
            ws4.cell(ws4.max_row, ci).border = border
    ws4.column_dimensions["A"].width = 32
    ws4.column_dimensions["B"].width = 28

    # Sheet 5: Thong_ke_NDVI_Tuong_Doi
    ws5 = wb.create_sheet("5_NDVI_Tuong_Doi")
    ws5.append(["Chỉ tiêu NDVI tương đối (Phương án B)", "Giá trị"])
    for ci in (1, 2):
        c = ws5.cell(1, ci)
        c.font, c.fill, c.border = hdr_font, hdr_fill, border
    if not ndvi:
        ws5.append(["Trạng thái", "CHƯA CÓ ORTHOMOSAIC — Chạy calibrate -> OpenDroneMap -> ndvi sau khi có ảnh."])
    else:
        for k, v in ndvi.items():
            ws5.append([k, str(v)])
            for ci in (1, 2):
                ws5.cell(ws5.max_row, ci).font = norm_font
                ws5.cell(ws5.max_row, ci).border = border
    ws5.column_dimensions["A"].width = 32
    ws5.column_dimensions["B"].width = 64

    # Sheet 6: Chat_luong_ghep_ODM
    ws6 = wb.create_sheet("6_Chat_luong_ghep_ODM")
    headers6 = [
        "Lượt ghép ODM",
        "Tổng ảnh đầu vào",
        "Ảnh ghép được",
        "Tỷ lệ ghép (%)",
        "Số mảng (components)",
        "Diện tích phủ (m2)",
        "GSD TB (cm/px)",
        "Sai số tái chiếu (px)",
        "Sai số GPS TB (m)",
        "Sai số GCP TB (m)",
        "Đánh giá (>=90%)",
    ]
    ws6.append(headers6)
    for ci in range(1, len(headers6) + 1):
        c = ws6.cell(1, ci)
        c.font, c.fill, c.border = hdr_font, hdr_fill, border
    for label, sub in [("No_GCP (không GCP)", "no_gcp"), ("With_GCP (có GCP)", "with_gcp")]:
        st = parse_odm_stats(out_root / "odm" / sub)
        if not st:
            ws6.append([label, "CHƯA CHẠY ODM"])
        else:
            ratio = st.get("used_image_ratio_pct")
            verdict = "ĐẠT" if (ratio is not None and ratio >= 90.0) else "CHƯA ĐẠT"
            ws6.append([
                label,
                st.get("total_images"),
                st.get("reconstructed_images"),
                ratio,
                st.get("components"),
                st.get("area_m2"),
                st.get("average_gsd_cm"),
                st.get("reprojection_error_px"),
                st.get("gps_avg_error_m"),
                st.get("gcp_rmse_m"),
                verdict,
            ])
        for ci in range(1, len(headers6) + 1):
            c = ws6.cell(ws6.max_row, ci)
            c.font, c.border = norm_font, border
    for ci in range(1, len(headers6) + 1):
        ws6.column_dimensions[openpyxl.utils.get_column_letter(ci)].width = 20

    wb.save(out_xlsx)
    return out_xlsx


def build_lab5_docx(
    root: Path,
    plan: Dict[str, Any],
    gcp_eval: Dict[str, Any],
    data_dir: str = "data",
    output_dir: str = "outputs",
) -> Path:
    """Sinh báo cáo Word Lab 5 định dạng Times New Roman 13 pt, giãn dòng 1.5."""
    data_root = root / data_dir
    out_root = root / output_dir
    rep_dir = out_root / "reports"
    rep_dir.mkdir(parents=True, exist_ok=True)
    out_docx = rep_dir / "Bao_cao_Lab5_Mini_Survey.docx"

    val = _load_json_if_exists(out_root / "qc" / "validation.json") or {}
    ndvi = _load_json_if_exists(out_root / "ndvi" / "ndvi_stats.json") or {}
    field_log_path = data_root / "metadata" / "field_log.yaml"
    flog = yaml.safe_load(field_log_path.read_text(encoding="utf-8")) if field_log_path.exists() else {}
    odm_no = parse_odm_stats(out_root / "odm" / "no_gcp")
    odm_gcp = parse_odm_stats(out_root / "odm" / "with_gcp")

    doc = Document()
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(13)
    normal.paragraph_format.line_spacing = 1.5

    def add_p(text: str, bold: bool = False, size: int = 13, align=WD_ALIGN_PARAGRAPH.JUSTIFY):
        p = doc.add_paragraph()
        p.alignment = align
        p.paragraph_format.line_spacing = 1.5
        r = p.add_run(text)
        r.font.name = "Times New Roman"
        r.font.size = Pt(size)
        r.bold = bold
        return p

    add_p("BÁO CÁO THỰC HÀNH LAB 5 — MINI-SURVEY VÀ GHÉP ẢNH ORTHOMOSAIC", bold=True, size=16, align=WD_ALIGN_PARAGRAPH.CENTER)
    crop_type = (flog or {}).get("crop_type") or "Cây trồng thực địa"
    lighting = (flog or {}).get("lighting_condition") or (flog or {}).get("weather") or "Thực địa"
    purpose = (flog or {}).get("purpose") or ""
    add_p(
        f"(Phương án B: tấm tham chiếu tự chế | Đối tượng: {crop_type} — {lighting})",
        size=13,
        align=WD_ALIGN_PARAGRAPH.CENTER,
    )

    add_p("1. Thông tin đợt khảo sát & Thiết kế lưới đi bộ", bold=True, size=14, align=WD_ALIGN_PARAGRAPH.LEFT)
    if flog:
        add_p(
            f"Mã khảo sát: {flog.get('survey_id', '')} | Ngày chụp: {flog.get('date', '')} "
            f"({flog.get('time_start', '')}–{flog.get('time_end', '')}). "
            f"Đối tượng chụp: {crop_type}. Điều kiện ánh sáng: {lighting}. "
            f"Thời tiết: {flog.get('weather', '')}, nhiệt độ: {flog.get('temperature_c', '')} °C. "
            f"Thiết lập máy: MAPIR Survey3W RGN, {flog.get('exposure_mode', 'Manual')}, "
            f"shutter {flog.get('shutter', '')} s, ISO {flog.get('iso', '')}, độ cao sào {flog.get('pole_height_m', plan['pole_height_m'])} m."
            + (f" Bối cảnh đợt chụp: {purpose}." if purpose else "")
        )
    add_p(
        f"Với diện tích mục tiêu {plan['area_width_m']} m × {plan['area_length_m']} m, camera MAPIR Survey3W RGN gắn sào ở độ cao "
        f"{plan['pole_height_m']} m (GSD ≈ {plan['gsd_cm_px']} cm/px, mỗi ảnh phủ {plan['footprint_width_m']} m × {plan['footprint_length_m']} m): "
        f"để đạt overlap dọc {int(plan['target_forward_overlap']*100)}% và ngang {int(plan['target_side_overlap']*100)}%, "
        f"khoảng cách giữa 2 lần chụp là {plan['forward_step_m']} m, khoảng cách giữa 2 đường đi song song là {plan['line_spacing_m']} m, "
        f"tốc độ đi bộ khuyến nghị ≤ {plan['recommended_walk_speed_m_s']} m/s (với chu kỳ chụp {plan['capture_interval_s']} s/ảnh), "
        f"tổng ước tính {plan['num_lines']} đường đi × {plan['shots_per_line']} ảnh = {plan['total_survey_shots']} ảnh khảo sát "
        f"(cộng tối thiểu {plan['recommended_calibration_shots']} ảnh hiệu chỉnh tấm trắng + dark frame)."
    )

    add_p("2. Trạng thái dữ liệu & Kiểm tra chất lượng (QC)", bold=True, size=14, align=WD_ALIGN_PARAGRAPH.LEFT)
    counts = val.get("counts", {})
    if not counts or counts.get("survey_shots", 0) == 0:
        add_p(
            "TRẠNG THÁI HIỆN TẠI: CHƯA CÓ ẢNH THỰC ĐỊA. Pipeline mã nguồn đã sẵn sàng; sau khi chép ảnh RAW+JPG vào "
            "data/calibration/ và data/survey/, chạy lại lệnh `python -m lab5.cli run-all` để cập nhật tự động toàn bộ số liệu QC, chuẩn hóa và báo cáo."
        )
    else:
        add_p(
            f"Tổng số ảnh hiệu chỉnh: {counts.get('calibration_total', 0)} (Dark: {counts.get('dark_frames', 0)}, "
            f"Tấm trắng: {counts.get('white_panel_shots', 0)}). Tổng số ảnh khảo sát lưới: {counts.get('survey_shots', 0)}. "
            f"Trạng thái kiểm tra toàn vẹn: {val.get('status', 'UNKNOWN')}."
        )

    add_p("3. Chất lượng ghép ảnh OpenDroneMap & So sánh sai số GCP", bold=True, size=14, align=WD_ALIGN_PARAGRAPH.LEFT)
    if odm_no:
        add_p(
            f"Lượt No_GCP: ghép được {odm_no['reconstructed_images']}/{odm_no['total_images']} ảnh "
            f"({odm_no['used_image_ratio_pct']}%, {odm_no.get('components')} mảng liền mạch), "
            f"diện tích phủ {odm_no.get('area_m2')} m², GSD TB {odm_no.get('average_gsd_cm')} cm/px, "
            f"sai số tái chiếu {odm_no.get('reprojection_error_px')} px, sai số GPS TB {odm_no.get('gps_avg_error_m')} m."
        )
    if odm_gcp:
        add_p(
            f"Lượt With_GCP: ghép được {odm_gcp['reconstructed_images']}/{odm_gcp['total_images']} ảnh "
            f"({odm_gcp['used_image_ratio_pct']}%, {odm_gcp.get('components')} mảng liền mạch), "
            f"diện tích phủ {odm_gcp.get('area_m2')} m², GSD TB {odm_gcp.get('average_gsd_cm')} cm/px, "
            f"sai số GCP TB {odm_gcp.get('gcp_rmse_m')} m."
        )
    if gcp_eval.get("status") == "COMPUTED":
        add_p(
            f"Tổng hợp bảng GCP ({gcp_eval['count']} điểm): RMSE không GCP = {gcp_eval['rmse_no_gcp_m']} m | "
            f"RMSE có GCP = {gcp_eval['rmse_with_gcp_m']} m | Mức cải thiện = {gcp_eval['improvement_pct']}%."
        )
    else:
        add_p("CHƯA CÓ SỐ LIỆU ĐO SAI SỐ GCP (điền kết quả đo thực tế vào gcp_points.csv sau khi ghép OpenDroneMap).")

    add_p("4. Bản đồ NDVI tương đối & Sàng lọc bất thường (Phục vụ Lab 6)", bold=True, size=14, align=WD_ALIGN_PARAGRAPH.LEFT)
    if ndvi:
        add_p(
            f"Nguồn: {ndvi['source_file']} | Tỷ lệ pixel hợp lệ: {ndvi['valid_pixel_ratio_pct']}% | "
            f"NDVI tương đối TB ± SD: {ndvi['ndvi_relative_mean']:+.4f} ± {ndvi['ndvi_relative_std']:.4f} | "
            f"Số ô sàng lọc ưu tiên xuất cho Lab 6: {ndvi['screening_alert_count']}. "
            "(Lưu ý: đây là tín hiệu sàng lọc tương đối, không phải chẩn đoán bệnh cây.)"
        )
        map_p = Path(ndvi.get("ndvi_map_png", ""))
        if map_p.exists():
            p_img = doc.add_paragraph()
            p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_img.add_run().add_picture(str(map_p), width=Cm(15.0))
    else:
        add_p("CHƯA CÓ ORTHOMOSAIC — Sẽ tự động sinh bản đồ NDVI tương đối và danh sách cảnh báo sàng lọc sau khi ghép ảnh bằng OpenDroneMap.")

    doc.save(out_docx)
    return out_docx
