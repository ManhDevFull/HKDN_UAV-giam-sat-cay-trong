"""Sinh báo cáo Excel (5 sheet) và Word (Times New Roman 13 pt, giãn dòng 1.5) cho Lab 6."""
from __future__ import annotations

import csv
import json
from pathlib import Path
from typing import Any, Dict, List

import openpyxl
from openpyxl.styles import Alignment, Border, Font as XLFont, PatternFill, Side
from openpyxl.utils import get_column_letter
from docx import Document
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.shared import Inches, Pt


def _load_csv(p: Path) -> List[Dict[str, Any]]:
    if not p.exists():
        return []
    with open(p, encoding="utf-8-sig", newline="") as f:
        return list(csv.DictReader(f))


def _style_sheet(ws, hdr_font, hdr_fill, norm_font, border) -> None:
    ws.views.sheetView[0].showGridLines = True
    for r in range(1, ws.max_row + 1):
        for c in range(1, ws.max_column + 1):
            cell = ws.cell(r, c)
            cell.border = border
            if r == 1:
                cell.font = hdr_font
                cell.fill = hdr_fill
                cell.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            else:
                cell.font = norm_font
                cell.alignment = Alignment(vertical="center", wrap_text=True)
    ws.row_dimensions[1].height = 28
    for c in range(1, ws.max_column + 1):
        max_len = max((len(str(ws.cell(r, c).value or "")) for r in range(1, ws.max_row + 1)), default=10)
        ws.column_dimensions[get_column_letter(c)].width = min(max(max_len + 4, 14), 52)


def build_lab6_excel(
    root: Path,
    det: Dict[str, Any],
    ev: Dict[str, Any],
    output_dir: str = "outputs",
    cfg: Dict[str, Any] | None = None,
    field_csv: Path | None = None,
    tuned_cmp: Dict[str, Any] | None = None,
) -> Path:
    """Sinh file Excel tổng hợp Lab 6 (7 sheet gồm chi tiết kiểm tra tại hiện trường & so sánh sau tinh chỉnh)."""
    rep_dir = root / output_dir / "reports"
    rep_dir.mkdir(parents=True, exist_ok=True)
    out_xlsx = rep_dir / "Bao_cao_so_lieu_Lab6.xlsx"

    wb = openpyxl.Workbook()
    hdr_font = XLFont(name="Times New Roman", size=11, bold=True, color="FFFFFF")
    hdr_fill = PatternFill("solid", fgColor="1F4E78")
    norm_font = XLFont(name="Times New Roman", size=11)
    thin = Side(style="thin", color="BFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    # Sheet 1: Tổng quan & Ước tính giảm công
    ws1 = wb.active
    assert ws1 is not None
    ws1.title = "1_Tong_quan_Giam_cong"
    ws1.append(["Hạng mục", "Giá trị", "Ghi chú"])
    conf = ev.get("confusion", {})
    if cfg and cfg.get("dataset_label"):
        ws1.append(["Đợt khảo sát / Đối tượng", cfg["dataset_label"], cfg.get("lighting_condition", "")])
    ws1.append(["Nguồn Orthomosaic", det.get("source_orthomosaic", ""), "Ghép thật bằng OpenDroneMap từ Lab 5"])
    ws1.append(["Hệ tọa độ (CRS)", det.get("crs", ""), "Tọa độ WGS84 (EPSG:4326) tính từ GeoTIFF"])
    ws1.append(["Định khung tín hiệu", f"{det.get('signal_type')} ({det.get('reference_type')})", det.get("disclaimer", "")])
    ws1.append(["Lưới phân vùng", det.get("grid", ""), f"Tổng số ô cây hợp lệ: {det.get('total_valid_units', 0)}"])
    ws1.append(["Số ô cảnh báo (HIGH / MEDIUM)", f"{det.get('alert_count', 0)} ({det.get('high_priority_count', 0)} HIGH, {det.get('medium_priority_count', 0)} MEDIUM)", f"Ngưỡng z ≤ {det.get('z_threshold_medium')} (HIGH ≤ {det.get('z_threshold_high')})"])
    ws1.append(["Mẫu đối chứng KHÔNG cảnh báo", det.get("non_alert_sample_count", 0), "Kiểm tra ngẫu nhiên để ước lượng tỷ lệ bỏ sót (FN)"])
    ws1.append(["Ước tính giảm công kiểm tra (%)", f"{det.get('estimated_workload_reduction_pct', 0):.1f}%", det.get("workload_statement", "")])
    ws1.append(["Trạng thái kiểm chứng thực địa", ev.get("status", ""), f"Đã kiểm tra: {ev.get('verified_rows', 0)}/{ev.get('total_rows', 0)} điểm"])
    ws1.append(["Recall = TP / (TP + FN)", conf.get("recall") if conf.get("recall") is not None else "Chờ dữ liệu thực địa", "Ưu tiên giữ Recall cao để tránh bỏ sót vùng cây có vấn đề"])
    ws1.append(["FPR = FP / (FP + TN)", conf.get("fpr") if conf.get("fpr") is not None else "Chờ dữ liệu thực địa", "Tỷ lệ báo động giả"])
    _style_sheet(ws1, hdr_font, hdr_fill, norm_font, border)

    # Đồng bộ trạng thái đã kiểm tra tại hiện trường vào Sheet 2 & Sheet 3 (tránh hiển thị PENDING cũ)
    verified_status_map: Dict[str, str] = {}
    if field_csv and field_csv.exists():
        for fr in _load_csv(field_csv):
            cid = (fr.get("check_id") or "").strip()
            act = (fr.get("actual_status") or "").strip()
            if cid and act and act.upper() != "PENDING":
                verified_status_map[cid] = act

    # Sheet 2: Danh sách cảnh báo
    ws2 = wb.create_sheet("2_Danh_sach_Canh_bao")
    alerts = _load_csv(Path(det["alerts_csv"]))
    ws2.append(["alert_id", "unit_id", "grid_cell", "longitude", "latitude", "px_x", "px_y", "relative_signal", "z_score", "priority", "status"])
    for a in alerts:
        aid = a.get("alert_id", "")
        row_vals = [a.get(k, "") for k in ["alert_id", "unit_id", "grid_cell", "longitude", "latitude", "px_x", "px_y", "relative_signal", "z_score", "priority"]]
        row_vals.append(verified_status_map.get(aid, a.get("status", "")))
        ws2.append(row_vals)
    _style_sheet(ws2, hdr_font, hdr_fill, norm_font, border)

    # Sheet 3: Mẫu đối chứng không cảnh báo
    ws3 = wb.create_sheet("3_Mau_Khong_Canh_bao")
    non_alerts = _load_csv(Path(det["non_alert_sample_csv"]))
    ws3.append(["alert_id", "unit_id", "grid_cell", "longitude", "latitude", "px_x", "px_y", "relative_signal", "z_score", "priority", "status"])
    for b in non_alerts:
        bid = b.get("alert_id", "")
        row_vals = [b.get(k, "") for k in ["alert_id", "unit_id", "grid_cell", "longitude", "latitude", "px_x", "px_y", "relative_signal", "z_score", "priority"]]
        row_vals.append(verified_status_map.get(bid, b.get("status", "")))
        ws3.append(row_vals)
    _style_sheet(ws3, hdr_font, hdr_fill, norm_font, border)

    # Sheet 4: Bảng kiểm chứng TP/FP/FN/TN
    ws4 = wb.create_sheet("4_Kiem_chung_TP_FP_FN_TN")
    ws4.append(["Hệ thống \\ Thực tế", "Thực tế CÓ vấn đề", "Thực tế BÌNH THƯỜNG", "Ghi chú"])
    ws4.append(["Hệ thống CÓ cảnh báo", conf.get("TP", 0), conf.get("FP", 0), "TP (Đúng) / FP (Báo động giả)"])
    ws4.append(["Hệ thống KHÔNG cảnh báo", conf.get("FN", 0), conf.get("TN", 0), "FN (Bỏ sót) / TN (Đúng)"])
    ws4.append(["Tổng số điểm đã đi kiểm thực địa", ev.get("verified_rows", 0), f"Còn chờ: {ev.get('pending_rows', 0)}", ev.get("split_note", "")])
    _style_sheet(ws4, hdr_font, hdr_fill, norm_font, border)

    # Sheet 5: Tinh chỉnh ngưỡng
    ws5 = wb.create_sheet("5_Tinh_chinh_Nguong")
    ws5.append(["Ngưỡng z-score", "TP", "FP", "FN", "TN", "Recall", "FPR", "Precision", "F1-score", "Accuracy", "Youden J (Rec-FPR)"])
    for row in ev.get("threshold_sweep", []):
        ws5.append([row["z_threshold"], row["TP"], row["FP"], row["FN"], row["TN"],
                    row["recall"] if row["recall"] is not None else "—",
                    row["fpr"] if row["fpr"] is not None else "—",
                    row["precision"] if row["precision"] is not None else "—",
                    row.get("f1") if row.get("f1") is not None else "—",
                    row.get("accuracy") if row.get("accuracy") is not None else "—",
                    row.get("youden_j") if row.get("youden_j") is not None else "—"])
    _style_sheet(ws5, hdr_font, hdr_fill, norm_font, border)

    # Sheet 6: Chi tiết kiểm tra tại hiện trường (đúng/sai & nguyên nhân 5 nhóm chuẩn)
    ws6 = wb.create_sheet("6_Chi_tiet_Kiem_tra_Hien_truong")
    cols6 = ["check_id", "grid_cell", "longitude", "latitude", "relative_signal", "z_score", "system_alert", "priority", "actual_status", "cause", "field_note"]
    ws6.append(["Mã điểm", "Ô lưới", "Kinh độ", "Vĩ độ", "NDVI tương đối", "z-score", "Hệ thống cảnh báo", "Mức ưu tiên", "Thực tế tại hiện trường", "Nguyên nhân (5 nhóm)", "Ghi chú kiểm tra tại hiện trường"])
    if field_csv and field_csv.exists():
        for r in _load_csv(field_csv):
            ws6.append([r.get(k, "") for k in cols6])
    _style_sheet(ws6, hdr_font, hdr_fill, norm_font, border)

    # Sheet 7: So sánh Trước vs Sau khi tinh chỉnh ngưỡng & chạy lại
    if tuned_cmp:
        ws7 = wb.create_sheet("7_So_sanh_Truoc_Sau_Nguong")
        b = tuned_cmp["before"]
        a = tuned_cmp["after"]
        cb = b.get("confusion", {})
        ca = a.get("confusion", {})
        ws7.append(["Chỉ tiêu so sánh", f"Trước tinh chỉnh (z ≤ {b['z_threshold']})", f"Sau tinh chỉnh (z ≤ {a['z_threshold']})", "Nhận xét"])
        ws7.append(["Số ô cảnh báo / tổng ô hợp lệ", f"{b['alert_count']} / {b['total_valid_units']}", f"{a['alert_count']} / {a['total_valid_units']}", "Chạy lại trực tiếp trên cùng Orthomosaic"])
        ws7.append(["Ước tính giảm công kiểm tra (%)", f"{b['workload_reduction_pct']}%", f"{a['workload_reduction_pct']}%", "Giảm số ô cần đi kiểm trực tiếp"])
        ws7.append(["TP (Báo đúng có vấn đề)", cb.get("TP", "—"), ca.get("TP", "—"), "Kiểm tra tại hiện trường"])
        ws7.append(["FP (Báo động giả)", cb.get("FP", "—"), ca.get("FP", "—"), "Báo động giả (bảng GCP / đất trống / bóng râm)"])
        ws7.append(["FN (Bỏ sót)", cb.get("FN", "—"), ca.get("FN", "—"), "Ước lượng từ mẫu ngẫu nhiên không cảnh báo"])
        ws7.append(["TN (Báo đúng bình thường)", cb.get("TN", "—"), ca.get("TN", "—"), "Cây sinh trưởng bình thường"])
        ws7.append(["Recall = TP / (TP + FN)", cb.get("recall", "—"), ca.get("recall", "—"), "Ưu tiên giữ cao để tránh bỏ sót"])
        ws7.append(["FPR = FP / (FP + TN)", cb.get("fpr", "—"), ca.get("fpr", "—"), "Tỷ lệ báo động giả"])
        ws7.append(["Precision = TP / (TP + FP)", cb.get("precision", "—"), ca.get("precision", "—"), "Độ chính xác khi báo cảnh báo"])
        ws7.append(["Kết luận chọn ngưỡng", "", "", tuned_cmp.get("rationale", "")])
        _style_sheet(ws7, hdr_font, hdr_fill, norm_font, border)

    wb.save(out_xlsx)
    return out_xlsx


def build_lab6_docx(
    root: Path,
    det: Dict[str, Any],
    ev: Dict[str, Any],
    output_dir: str = "outputs",
    cfg: Dict[str, Any] | None = None,
    tuned_cmp: Dict[str, Any] | None = None,
) -> Path:
    """Sinh báo cáo Word Lab 6 định dạng Times New Roman 13 pt, giãn dòng 1.5."""
    rep_dir = root / output_dir / "reports"
    rep_dir.mkdir(parents=True, exist_ok=True)
    out_docx = rep_dir / "Bao_cao_Lab6_Phat_hien_bat_thuong.docx"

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

    add_p("BÁO CÁO LAB 6 — PHÁT HIỆN BẤT THƯỜNG VÀ KIỂM CHỨNG THỰC ĐỊA", bold=True, size=15, align=WD_ALIGN_PARAGRAPH.CENTER)
    subtitle = (
        f"Đối tượng: {cfg['dataset_label']} ({cfg.get('lighting_condition', '')})"
        if (cfg and cfg.get("dataset_label"))
        else "Dự án AgriScan — Hệ thống sàng lọc bằng tín hiệu tương đối (KHÔNG chẩn đoán bệnh cây)"
    )
    add_p(subtitle, size=12, align=WD_ALIGN_PARAGRAPH.CENTER)

    add_p("1. Đầu vào Orthomosaic và thuật toán sàng lọc (M5)", bold=True)
    add_p(
        f"Dữ liệu đầu vào là Orthomosaic GeoTIFF thật ghép từ Lab 5 ({Path(det['source_orthomosaic']).name}, "
        f"hệ tọa độ {det.get('crs')}). Khu vực được chia lưới {det.get('grid')} ô; trên {det.get('total_valid_units')} ô có dữ liệu hợp lệ, "
        f"mặt bằng NDVI tương đối trung vị đạt {det.get('ref_median_ndvi'):+.4f} (độ lệch chuẩn bền vững σ = {det.get('robust_std_ndvi'):.4f}). "
        f"Với ngưỡng z ≤ {det.get('z_threshold_medium')} (ưu tiên HIGH khi z ≤ {det.get('z_threshold_high')}), hệ thống phát hiện "
        f"{det.get('alert_count')} ô cảnh báo ({det.get('high_priority_count')} HIGH, {det.get('medium_priority_count')} MEDIUM) và chọn ngẫu nhiên "
        f"{det.get('non_alert_sample_count')} ô không cảnh báo (B001–B{det.get('non_alert_sample_count'):03d}) để đi kiểm chứng tỷ lệ bỏ sót (FN)."
    )

    map_png = Path(det.get("anomaly_map_png", ""))
    if map_png.exists():
        p_img = doc.add_paragraph()
        p_img.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p_img.add_run().add_picture(str(map_png), width=Inches(5.8))
        add_p("Hình 1. Bản đồ sàng lọc bất thường NDVI tương đối (khung đỏ/cam: cảnh báo; khung xanh nét đứt: mẫu kiểm chứng FN).", size=11, align=WD_ALIGN_PARAGRAPH.CENTER)

    add_p("2. Ước tính giảm công kiểm tra thực địa", bold=True)
    add_p(det.get("workload_statement", ""))

    add_p("3. Kết quả kiểm chứng thực địa (TP / FP / FN / TN) & Thảo luận ưu tiên ngưỡng", bold=True)
    conf = ev.get("confusion", {})
    if ev.get("verified_rows", 0) > 0:
        add_p(
            f"Kết quả kiểm tra tại hiện trường trên {ev['verified_rows']}/{ev['total_rows']} điểm "
            f"(gồm toàn bộ các ô cảnh báo và mẫu ngẫu nhiên không cảnh báo): "
            f"TP = {conf['TP']}, FP = {conf['FP']}, FN = {conf['FN']}, TN = {conf['TN']}; "
            f"Recall = {conf['recall']}, FPR = {conf['fpr']}, Precision = {conf['precision']}."
        )
        causes_tp = conf.get("causes_tp") or {}
        causes_fp = conf.get("causes_fp") or {}
        causes_fn = conf.get("causes_fn") or {}
        if causes_tp or causes_fp or causes_fn:
            add_p(
                f"Phân tích nguyên nhân ghi nhận khi kiểm tra tại hiện trường: "
                f"TP (đúng bất thường) = {causes_tp}; "
                f"FP (báo động giả) = {causes_fp}; "
                f"FN (bỏ sót) = {causes_fn}."
            )
    else:
        add_p(
            f"Trạng thái hiện tại: CHỜ ĐI KIỂM CHỨNG THỰC ĐỊA (0/{ev.get('total_rows', 0)} điểm đã điền trong data/field_verification.csv). "
            "Nhóm không tự giả lập số liệu TP/FP/FN/TN. Sau khi mang danh sách cảnh báo (A001...) và mẫu đối chứng (B001...) ra vườn ghi nhận thực tế, "
            "chạy lại lệnh `python -m lab6.cli run-all` để tự động tính Recall, FPR và bảng tinh chỉnh ngưỡng."
        )

    add_p(
        "Thảo luận mục tiêu sàng lọc: Vì AgriScan là công cụ sàng lọc giúp người trồng khoanh vùng kiểm tra sớm (không tự phun thuốc hay chẩn đoán bệnh), "
        "cần ưu tiên giữ tỷ lệ phát hiện (Recall) cao để hạn chế bỏ sót (FN) những vùng cây bắt đầu stress, chấp nhận một tỷ lệ báo động giả (FP) vừa phải "
        "(ví dụ bóng râm, đất trống, bảng GCP hoặc tán cây non) sẽ được loại bỏ nhanh khi kiểm tra trực tiếp bằng mắt."
    )

    if tuned_cmp:
        b = tuned_cmp["before"]
        a = tuned_cmp["after"]
        cb = b.get("confusion", {})
        ca = a.get("confusion", {})
        add_p("4. Tinh chỉnh ngưỡng, chạy lại và so sánh Trước vs Sau", bold=True)
        add_p(
            f"Nhóm tiến hành chạy lại mô-đun phát hiện bất thường với ngưỡng tinh chỉnh z ≤ {a['z_threshold']} "
            f"(so với ngưỡng ban đầu z ≤ {b['z_threshold']}): "
            f"số ô cảnh báo thay đổi từ {b['alert_count']}/{b['total_valid_units']} (giảm công {b['workload_reduction_pct']}%) "
            f"sang {a['alert_count']}/{a['total_valid_units']} (giảm công {a['workload_reduction_pct']}%). "
            f"Trên kết quả kiểm tra tại hiện trường: "
            f"TP = {cb.get('TP')} → {ca.get('TP')}, FP = {cb.get('FP')} → {ca.get('FP')}, "
            f"FN = {cb.get('FN')} → {ca.get('FN')}, TN = {cb.get('TN')} → {ca.get('TN')}; "
            f"Recall = {cb.get('recall')} → {ca.get('recall')}, FPR = {cb.get('fpr')} → {ca.get('fpr')}, "
            f"Precision = {cb.get('precision')} → {ca.get('precision')}."
        )
        if tuned_cmp.get("rationale"):
            add_p(f"Nhận xét & quyết định chọn ngưỡng: {tuned_cmp['rationale']}")
        tuned_png = Path(a.get("anomaly_map_png", ""))
        if tuned_png.exists():
            p_img2 = doc.add_paragraph()
            p_img2.alignment = WD_ALIGN_PARAGRAPH.CENTER
            p_img2.add_run().add_picture(str(tuned_png), width=Inches(5.8))
            add_p(
                f"Hình 2. Bản đồ sàng lọc bất thường sau khi tinh chỉnh ngưỡng (z ≤ {a['z_threshold']}) và chạy lại.",
                size=11,
                align=WD_ALIGN_PARAGRAPH.CENTER,
            )

    doc.save(str(out_docx))
    return out_docx
