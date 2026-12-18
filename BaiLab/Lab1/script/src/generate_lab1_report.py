"""Update Lab1/Lab1.xlsx and generate Lab1/Bao_cao_Lab1_Lam_quen_thiet_bi.docx from real CSV outputs."""
from pathlib import Path
import sys
import pandas as pd
import openpyxl
from openpyxl.styles import Font as XLFont, PatternFill, Alignment, Border, Side

from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.table import WD_TABLE_ALIGNMENT, WD_ALIGN_VERTICAL
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import qn, nsdecls

SRC_DIR = Path(__file__).resolve().parent
SCRIPT_ROOT = SRC_DIR.parent
LAB1_ROOT = SCRIPT_ROOT.parent
RESULTS_DIR = SCRIPT_ROOT / "results"

sys.path.insert(0, str(SRC_DIR))
import lab1_analyze as la  # noqa: E402


def load_real_data():
    single_path = RESULTS_DIR / "ket_qua_single_shots.csv"
    interv_path = RESULTS_DIR / "ket_qua_20_anh.csv"
    lan2_path = RESULTS_DIR / "ket_qua_anh_chup_2.csv"
    df_s = pd.read_csv(single_path)
    df_i = pd.read_csv(interv_path)
    df_l2 = pd.read_csv(lan2_path) if lan2_path.exists() and lan2_path.stat().st_size > 0 else pd.DataFrame()

    # Re-apply updated GPS validator so 0 deg 0' 0.00" A/N/E is classified accurately as LOI_GPS_KINH_DO_0
    for df_cur, p_cur in [(df_s, single_path), (df_i, interv_path), (df_l2, lan2_path)]:
        if not df_cur.empty:
            df_cur["trang_thai_gps"] = [
                la.check_gps_status(lat, lon)
                for lat, lon in zip(df_cur["exif_GPSLatitude"], df_cur["exif_GPSLongitude"])
            ]
            df_cur.to_csv(p_cur, index=False, encoding="utf-8-sig")
    return df_s, df_i, df_l2


def update_lab1_excel(df_s: pd.DataFrame, df_i: pd.DataFrame, df_l2: pd.DataFrame | None = None):
    xlsx_path = LAB1_ROOT / "Lab1.xlsx"
    df_all = pd.concat([df_s, df_i], ignore_index=True)
    by_stem = {row["ma_anh"]: row for _, row in df_all.iterrows()}

    wb = openpyxl.load_workbook(xlsx_path)
    hdr_font = XLFont(name="Times New Roman", size=11, bold=True, color="FFFFFF")
    hdr_fill = PatternFill("solid", fgColor="1F4E78")
    norm_font = XLFont(name="Times New Roman", size=11)
    bold_font = XLFont(name="Times New Roman", size=11, bold=True)
    err_fill = PatternFill("solid", fgColor="FCE4D6")
    warn_fill = PatternFill("solid", fgColor="FFF2CC")
    ok_fill = PatternFill("solid", fgColor="E2EFDA")
    thin = Side(style="thin", color="BFBFBF")
    border = Border(left=thin, right=thin, top=thin, bottom=thin)

    # 0. Đổi tên 3 sheet gốc của Lần 1 thêm đuôi "lần 1" (idempotent) và xóa sheet cũ thừa
    rename_map = {
        "So sánh RAW và JPG": "So sánh RAW và JPG lần 1",
        "EXIF_GPS": "EXIF_GPS lần 1",
        "RAW": "RAW lần 1",
    }
    for old_n, new_n in rename_map.items():
        if old_n in wb.sheetnames and new_n not in wb.sheetnames:
            wb[old_n].title = new_n
        elif old_n in wb.sheetnames and new_n in wb.sheetnames:
            del wb[old_n]
    for obsolete in ("Tong_hop_QC_30_anh", "Anh_Chup_2"):
        if obsolete in wb.sheetnames:
            del wb[obsolete]

    def _clean_xl(v):
        if isinstance(v, str):
            return "".join(ch for ch in v if ord(ch) >= 32).strip()
        return v

    # 1. Update EXIF_GPS lần 1 sheet
    ws_exif = wb["EXIF_GPS lần 1"]
    ws_exif.cell(1, 9, "Trạng thái GPS (QC)").font = hdr_font
    ws_exif.cell(1, 9).fill = hdr_fill
    ws_exif.cell(1, 9).alignment = Alignment(horizontal="center", vertical="center")
    for r in range(2, ws_exif.max_row + 1):
        fname = ws_exif.cell(r, 1).value
        if not fname:
            continue
        stem = str(fname).rsplit(".", 1)[0]
        row = by_stem.get(stem)
        if row is None:
            continue
        status = row["trang_thai_gps"]
        c8 = ws_exif.cell(r, 8)
        c9 = ws_exif.cell(r, 9)
        if status == "HOP_LE":
            c8.value = "Có"
            c9.value = "Hợp lệ (Đà Nẵng)"
            c9.fill = ok_fill
        else:
            c8.value = "Có (Lỗi kinh độ ≈ 0°)"
            c9.value = f"LỖI GPS: {status} ({row['exif_GPSLongitude']})"
            c8.fill = err_fill
            c9.fill = err_fill
        c9.font = norm_font
        c9.border = border
    ws_exif.column_dimensions["H"].width = 24
    ws_exif.column_dimensions["I"].width = 48

    # 2. Update RAW lần 1 sheet
    ws_raw = wb["RAW lần 1"]
    for col, title in [
        (9, "Tỷ lệ >= 80% (%)"),
        (10, "Tỷ lệ bão hòa (%)"),
        (11, "Trạng thái phơi sáng (QC)"),
    ]:
        cell = ws_raw.cell(1, col, title)
        cell.font = hdr_font
        cell.fill = hdr_fill
        cell.alignment = Alignment(horizontal="center", vertical="center")
    for r in range(2, ws_raw.max_row + 1):
        fname = ws_raw.cell(r, 1).value
        if not fname:
            continue
        stem = str(fname).rsplit(".", 1)[0]
        row = by_stem.get(stem)
        if row is None:
            continue
        c9 = ws_raw.cell(r, 9, round(float(row["raw_ty_le_ge_80pct"]), 2))
        c10 = ws_raw.cell(r, 10, round(float(row["raw_ty_le_bao_hoa_pct"]), 2))
        qc = str(row["raw_trang_thai_phoi_sang"])
        c11 = ws_raw.cell(r, 11, qc)
        for c in (c9, c10, c11):
            c.font = norm_font
            c.border = border
        c11.fill = err_fill if qc == "CHAY_SANG" else (warn_fill if "CANH_BAO" in qc else ok_fill)
    ws_raw.column_dimensions["I"].width = 18
    ws_raw.column_dimensions["J"].width = 18
    ws_raw.column_dimensions["K"].width = 26

    # 3. Populate Kết luận sheet
    ws_kl = wb["Kết luận"]
    ws_kl.delete_rows(1, ws_kl.max_row + 1)
    n_sat_s = int((df_s["raw_trang_thai_phoi_sang"] == "CHAY_SANG").sum())
    n_sat_i = int((df_i["raw_trang_thai_phoi_sang"] == "CHAY_SANG").sum())
    n_warn = int((df_all["raw_trang_thai_phoi_sang"] == "CANH_BAO_>80%").sum())

    rows_kl = [
        ("KẾT LUẬN LAB 1 — LÀM QUEN THIẾT BỊ MAPIR SURVEY3W RGN", None),
        ("Hạng mục", "Nội dung đánh giá từ dữ liệu thực tế (30 cặp ảnh RAW + JPG)"),
        (
            "1. Thiết bị & Dữ liệu thu thập",
            "Camera MAPIR Survey3W_RGN (ống kính 3.4 mm, f/2.8), tổng cộng 30 cặp ảnh RAW + JPG: "
            "10 ảnh đơn (single shots) các vật thể khác nhau và 20 ảnh chế độ hẹn giờ (intervalometer). "
            "Thiết lập khóa thủ công (Manual): ISO 100, tốc độ màn trập 1/125 s.",
        ),
        (
            "2. So sánh RAW vs JPG",
            "Ảnh RAW có dung lượng cố định 18.000.000 bytes (17,17 MB), độ sâu 12-bit (dải 0–4095, trần thực tế "
            "cảm biến ~3947–3948 DN), ma trận 2D Bayer (3000×4000), không nén — bắt buộc dùng cho phân tích định lượng. "
            "Ảnh JPG dung lượng 3,03–3,82 MB, 8-bit/kênh (3000×4000×3), đã nén mất dữ liệu, chỉ dùng xem nhanh và "
            "trích xuất metadata EXIF/GPS.",
        ),
        (
            "3. Đánh giá phơi sáng & Kết luận theo điều kiện thời tiết",
            f"• Lần 1 (17/11/2026 — ngoài trời nắng trực tiếp Đà Nẵng, 1/125 s, ISO 100): BỊ CHÁY SÁNG nặng với "
            f"{n_sat_s + n_sat_i}/30 ảnh CHAY_SANG ({n_sat_s}/10 ảnh đơn, {n_sat_i}/20 ảnh intervalometer) và {n_warn}/30 ảnh "
            "CANH_BAO_>80% (chaucay 4,52%, cotbetong 10,28%, oto 2,81%, post 1,44%, 010 1,03%).\n"
            "• Lần 2 (16/12/2026 — thời tiết âm u, nhiều mây, không có nắng, nhiệt độ 26 °C, thử 3 tốc độ ở ISO 100): "
            "1/500 s (11/11 OK nhưng quá tối, Mean=32,9 DN, P99 NIR=97 DN); 1/8 s (4/10 CHAY_SANG, P99 chạm 3947 DN, tới 19,76% >=80%); "
            "1/30 s (8/11 OK, Mean=405,8 DN, P99 TB R/G/NIR=1561/1801/1092 DN, cân bằng tốt nhất).\n"
            "• Kết luận: Tùy thuộc vào điều kiện thời tiết mà sẽ có các thiết lập máy phù hợp khác nhau; trong lần chụp Lần 2 này, "
            "thiết lập máy phù hợp với thời tiết âm u, nhiều mây, không có nắng (26 °C) là Manual, ISO 100, tốc độ màn trập 1/30 s "
            "(1/30 s – 1/60 s khi có tấm trắng). Khi chụp ngoài trời nắng gắt Đà Nẵng cần tăng lên 1/500 s – 1/2000 s và luôn kiểm tra RAW < 80% trước khi chụp.",
        ),
        (
            "4. Bất thường GPS (Lần 1 & Lần 2)",
            "• Lần 1 (30 ảnh): 28/30 ảnh hợp lệ tại Đà Nẵng (~16°04'39\"N, 108°12'46\"E); có 2/20 ảnh intervalometer lỗi kinh độ ≈ 0°: "
            "2026_1117_015252_012 (0 deg 1' 51.60\") và 2026_1117_015320_026 (0 deg 0' 0.00\" A). Độ cao GPS bị âm (18,4 m Below Sea Level).\n"
            "• Lần 2 (32 ảnh): 30/32 ảnh hợp lệ; có 2 ảnh lỗi GPS = 0°: 2026_1216_083446_001 (ảnh thử sáng chưa fix vệ tinh) và "
            "2026_1216_093534_053 (0 deg 0' 0.00\" 1 — mất lock kinh độ tạm thời). Pipeline M1.3/M3 cần lọc tự động tọa độ ngoài vùng khảo sát.",
        ),
        (
            "5. Đồng hồ camera (đã sửa UTC+7) & Nhịp chụp intervalometer",
            "Lần 1 bị lệch giờ (EXIF ghi 01:24–01:53 dù chụp ban ngày). Đến Lần 2 (16/12/2026), đồng hồ camera ĐÃ ĐƯỢC CHỈNH VỀ ĐÚNG GIỜ VIỆT NAM (UTC+7), "
            "xác minh trực tiếp qua EXIF (08:34:47 và 09:29:12–09:36:09). Ở chế độ intervalometer đặt 2 giây (Lần 1), khoảng cách thực tế là 4 giây/ảnh do tốc độ ghi RAW+JPG (~2,75 s).",
        ),
        (
            "6. Việc cần làm tiếp theo",
            "(1) Giữ cố định đồng hồ UTC+7 đã chỉnh; (2) Khi trời nắng gắt trưa (11h–12h), chụp test dải 1/250–1/2000 s trên tấm trắng cho Lab 2B; "
            "(3) Đưa toàn bộ script Lab 1 và tài liệu nhẹ lên repo Git (không commit .RAW/.JPG/.venv).",
        ),
    ]
    ws_kl.merge_cells("A1:B1")
    ws_kl.cell(1, 1, rows_kl[0][0]).font = XLFont(name="Times New Roman", size=14, bold=True, color="1F4E78")
    ws_kl.cell(1, 1).alignment = Alignment(horizontal="left", vertical="center")
    ws_kl.row_dimensions[1].height = 28

    for idx, (k, v) in enumerate(rows_kl[1:], start=2):
        c1 = ws_kl.cell(idx, 1, k)
        c2 = ws_kl.cell(idx, 2, v)
        if idx == 2:
            c1.font = hdr_font
            c2.font = hdr_font
            c1.fill = hdr_fill
            c2.fill = hdr_fill
            c1.alignment = Alignment(horizontal="center", vertical="center")
            c2.alignment = Alignment(horizontal="center", vertical="center")
            ws_kl.row_dimensions[idx].height = 24
        else:
            c1.font = bold_font
            c2.font = norm_font
            c1.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
            c2.alignment = Alignment(horizontal="left", vertical="top", wrap_text=True)
            ws_kl.row_dimensions[idx].height = 128 if idx == 5 else (96 if idx == 6 else 64)
        c1.border = border
        c2.border = border

    ws_kl.column_dimensions["A"].width = 34
    ws_kl.column_dimensions["B"].width = 96

    # 3b. Tạo/cập nhật 3 sheet riêng cho Lần chụp 2 (So sánh RAW và JPG, EXIF_GPS, RAW)
    for s2_name in ("So sánh RAW và JPG lần chụp 2", "EXIF_GPS lần chụp 2", "RAW lần chụp 2"):
        if s2_name in wb.sheetnames:
            del wb[s2_name]

    if df_l2 is not None and not df_l2.empty:
        # Sheet: So sánh RAW và JPG lần chụp 2
        ws_cmp2 = wb.create_sheet(title="So sánh RAW và JPG lần chụp 2")
        cmp2_headers = [
            "STT", "Tên RAW", "Tên JPG", "Dung lượng RAW", "Dung lượng JPG",
            "Shape RAW", "Kích thước JPG", "Dtype RAW", "Bit depth RAW", "Bit depth JPG",
        ]
        for ci, ht in enumerate(cmp2_headers, start=1):
            c = ws_cmp2.cell(1, ci, ht)
            c.font = hdr_font
            c.fill = hdr_fill
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = border
        ws_cmp2.row_dimensions[1].height = 26
        for idx2, (_, row) in enumerate(df_l2.iterrows(), start=1):
            raw_mb = f"{float(row['dung_luong_raw_byte']) / (1024 * 1024):.2f} MB"
            jpg_mb = f"{float(row['dung_luong_jpg_byte']) / (1024 * 1024):.2f} MB"
            vals = [
                idx2,
                _clean_xl(str(row["ten_raw"])),
                _clean_xl(str(row["ten_jpg"])),
                raw_mb,
                jpg_mb,
                _clean_xl(str(row["raw_kich_thuoc_ma_tran"])),
                _clean_xl(str(row["jpg_kich_thuoc_ma_tran"])),
                _clean_xl(str(row["raw_kieu_du_lieu"])),
                "12-bit",
                "8-bit/kênh (3 kênh RGB)",
            ]
            for ci, v in enumerate(vals, start=1):
                c = ws_cmp2.cell(idx2 + 1, ci, v)
                c.font = norm_font
                c.border = border
                c.alignment = Alignment(horizontal="left" if ci in (2, 3) else "center", vertical="center")
        for ci, w in enumerate([6, 28, 28, 16, 16, 16, 18, 12, 14, 24], start=1):
            ws_cmp2.column_dimensions[openpyxl.utils.get_column_letter(ci)].width = w

        # Sheet: EXIF_GPS lần chụp 2
        ws_exif2 = wb.create_sheet(title="EXIF_GPS lần chụp 2")
        exif2_headers = [
            "Tên file", "Định dạng", "DateTimeOriginal", "GPSLatitude", "GPSLongitude",
            "ISO", "ExposureTime", "Có tọa độ?", "Trạng thái GPS (QC)",
        ]
        for ci, ht in enumerate(exif2_headers, start=1):
            c = ws_exif2.cell(1, ci, ht)
            c.font = hdr_font
            c.fill = hdr_fill
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = border
        ws_exif2.row_dimensions[1].height = 26
        for idx2, (_, row) in enumerate(df_l2.iterrows(), start=1):
            status = _clean_xl(str(row["trang_thai_gps"]))
            lat_s = _clean_xl(str(row["exif_GPSLatitude"]))
            lon_s = _clean_xl(str(row["exif_GPSLongitude"]))
            if status == "HOP_LE":
                has_gps = "Có"
                qc_gps_txt = "Hợp lệ (Đà Nẵng)"
            else:
                has_gps = "Có (Lỗi kinh độ ≈ 0°)"
                qc_gps_txt = f"LỖI GPS: {status} ({lon_s})"
            vals = [
                _clean_xl(str(row["ten_jpg"])),
                _clean_xl(str(row["jpg_dinh_dang"])),
                _clean_xl(str(row["exif_DateTimeOriginal"])),
                lat_s,
                lon_s,
                int(row["exif_ISO"]),
                _clean_xl(str(row["exif_ExposureTime"])),
                has_gps,
                qc_gps_txt,
            ]
            for ci, v in enumerate(vals, start=1):
                c = ws_exif2.cell(idx2 + 1, ci, v)
                c.font = norm_font
                c.border = border
                c.alignment = Alignment(horizontal="left" if ci in (1, 9) else "center", vertical="center")
            if status == "HOP_LE":
                ws_exif2.cell(idx2 + 1, 9).fill = ok_fill
            else:
                ws_exif2.cell(idx2 + 1, 8).fill = err_fill
                ws_exif2.cell(idx2 + 1, 9).fill = err_fill
        for ci, w in enumerate([28, 12, 22, 22, 24, 8, 14, 24, 46], start=1):
            ws_exif2.column_dimensions[openpyxl.utils.get_column_letter(ci)].width = w

        # Sheet: RAW lần chụp 2
        ws_raw2 = wb.create_sheet(title="RAW lần chụp 2")
        raw2_headers = [
            "Tên RAW", "Shape", "Dtype", "Min", "Max", "Mean", "P01", "P99",
            "Tỷ lệ >= 80% (%)", "Tỷ lệ bão hòa (%)", "Trạng thái phơi sáng (QC)",
        ]
        for ci, ht in enumerate(raw2_headers, start=1):
            c = ws_raw2.cell(1, ci, ht)
            c.font = hdr_font
            c.fill = hdr_fill
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = border
        ws_raw2.row_dimensions[1].height = 26
        for idx2, (_, row) in enumerate(df_l2.iterrows(), start=1):
            qc = _clean_xl(str(row["raw_trang_thai_phoi_sang"]))
            vals = [
                _clean_xl(str(row["ten_raw"])),
                _clean_xl(str(row["raw_kich_thuoc_ma_tran"])),
                _clean_xl(str(row["raw_kieu_du_lieu"])),
                int(row["raw_min"]),
                int(row["raw_max"]),
                round(float(row["raw_trung_binh"]), 2),
                int(row["raw_phan_vi_1"]),
                int(row["raw_phan_vi_99"]),
                round(float(row["raw_ty_le_ge_80pct"]), 2),
                round(float(row["raw_ty_le_bao_hoa_pct"]), 2),
                qc,
            ]
            for ci, v in enumerate(vals, start=1):
                c = ws_raw2.cell(idx2 + 1, ci, v)
                c.font = norm_font
                c.border = border
                c.alignment = Alignment(horizontal="left" if ci == 1 else "center", vertical="center")
            ws_raw2.cell(idx2 + 1, 11).fill = err_fill if qc == "CHAY_SANG" else (warn_fill if "CANH_BAO" in qc else ok_fill)
        for ci, w in enumerate([28, 16, 10, 8, 8, 12, 8, 8, 18, 18, 26], start=1):
            ws_raw2.column_dimensions[openpyxl.utils.get_column_letter(ci)].width = w

    # 4. Create/replace unified all-images QC summary sheet (Lần 1 + Lần 2)
    sheet_qc_name = "Tong_hop_QC_Tat_ca"
    if sheet_qc_name in wb.sheetnames:
        del wb[sheet_qc_name]
    ws_qc = wb.create_sheet(title=sheet_qc_name)

    qc_headers = [
        "Tên ảnh",
        "Bộ ảnh",
        "Shutter",
        "ISO",
        "P99 Red (B00)",
        "P99 Green (B01/10)",
        "P99 NIR (B11)",
        "GPS (Lat, Lon)",
        "Trạng thái GPS",
        "QC Phơi sáng",
    ]
    for col_idx, h_text in enumerate(qc_headers, start=1):
        c = ws_qc.cell(1, col_idx, h_text)
        c.font = hdr_font
        c.fill = hdr_fill
        c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
        c.border = border
    ws_qc.row_dimensions[1].height = 28

    tagged_frames = [
        ("Lần 1 — Ảnh đơn (10)", df_s),
        ("Lần 1 — Intervalometer (20)", df_i),
    ]
    if df_l2 is not None and not df_l2.empty:
        tagged_frames.append((f"Lần 2 — Kiểm tra ({len(df_l2)})", df_l2))
    r_idx = 2
    for group_label, df_grp in tagged_frames:
        for _, row in df_grp.iterrows():
            p99_red = round(float(row["raw_bayer00_phan_vi_99"]), 1)
            p99_green = round(
                max(float(row["raw_bayer01_phan_vi_99"]), float(row["raw_bayer10_phan_vi_99"])),
                1,
            )
            p99_nir = round(float(row["raw_bayer11_phan_vi_99"]), 1)
            def _clean_xl(v):
                if isinstance(v, str):
                    return "".join(ch for ch in v if ord(ch) >= 32).strip()
                return v

            gps_str = _clean_xl(f"{row['exif_GPSLatitude']} | {row['exif_GPSLongitude']}")
            gps_status = _clean_xl(str(row["trang_thai_gps"]))
            exp_qc = _clean_xl(str(row["raw_trang_thai_phoi_sang"]))
            vals = [
                _clean_xl(str(row["ma_anh"])),
                group_label,
                _clean_xl(str(row["exif_ExposureTime"])),
                int(row["exif_ISO"]),
                p99_red,
                p99_green,
                p99_nir,
                gps_str,
                gps_status,
                exp_qc,
            ]
            for c_idx, val in enumerate(vals, start=1):
                cell = ws_qc.cell(r_idx, c_idx, val)
                cell.font = norm_font
                cell.border = border
                cell.alignment = Alignment(
                    horizontal="left" if c_idx in (1, 2, 8) else "center",
                    vertical="center",
                )
            # Highlight GPS & Exposure QC cells
            c_gps = ws_qc.cell(r_idx, 9)
            c_gps.fill = ok_fill if gps_status == "HOP_LE" else err_fill
            c_exp = ws_qc.cell(r_idx, 10)
            c_exp.fill = (
                err_fill if exp_qc == "CHAY_SANG" else (warn_fill if "CANH_BAO" in exp_qc else ok_fill)
            )
            # Highlight individual channel P99 >= 80% (3157.6 DN) or saturated (>= 3940 DN)
            for c_ch, p99_val in ((5, p99_red), (6, p99_green), (7, p99_nir)):
                if p99_val >= 3940:
                    ws_qc.cell(r_idx, c_ch).fill = err_fill
                elif p99_val >= 3157.6:
                    ws_qc.cell(r_idx, c_ch).fill = warn_fill
            r_idx += 1

    # Add explanatory note row
    note_row = r_idx + 1
    ws_qc.merge_cells(start_row=note_row, start_column=1, end_row=note_row, end_column=10)
    c_note = ws_qc.cell(
        note_row,
        1,
        "Ghi chú: Cảm biến Sony IMX117 (mẫu Bayer RGGB) gắn bộ lọc MAPIR RGN: B00 = Red (660 nm), "
        "B01/B10 = Green (550 nm, lấy max hai mặt phẳng G để kiểm tra bảo thủ), B11 = NIR (850 nm). "
        "Ngưỡng cảnh báo 80% = 3157,6 DN (vàng); ngưỡng bão hòa >= 3940 DN (đỏ).",
    )
    c_note.font = XLFont(name="Times New Roman", size=10, italic=True)
    c_note.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
    ws_qc.row_dimensions[note_row].height = 30

    qc_widths = [28, 22, 10, 8, 15, 18, 15, 42, 22, 18]
    for col_idx, w in enumerate(qc_widths, start=1):
        col_letter = openpyxl.utils.get_column_letter(col_idx)
        ws_qc.column_dimensions[col_letter].width = w

    # 5. Create/replace shutter comparison sheet for Lan2 (overcast, cloudy, 26°C)
    sheet_sh_name = "So_sanh_Shutter_Lan2"
    if sheet_sh_name in wb.sheetnames:
        del wb[sheet_sh_name]
    if df_l2 is not None and not df_l2.empty:
        ws_sh = wb.create_sheet(title=sheet_sh_name)
        ws_sh.merge_cells("A1:K1")
        ws_sh.cell(
            1, 1,
            "SO SÁNH DẢI TỐC ĐỘ MÀN TRẬP LẦN 2 (16/12/2026) — THỜI TIẾT ÂM U, NHIỀU MÂY, KHÔNG NẮNG, 26 °C (ISO 100, MANUAL)"
        ).font = XLFont(name="Times New Roman", size=12, bold=True, color="1F4E78")
        ws_sh.row_dimensions[1].height = 26

        sh_headers = [
            "Shutter", "Số ảnh", "Mean DN TB", "P99 Red TB", "P99 Green TB", "P99 NIR TB",
            "Max >=80% (%)", "Max Bão hòa (%)", "Số ảnh OK / Cảnh báo / Cháy", "Lỗi GPS", "Đánh giá (Trời âm u 26 °C)"
        ]
        for ci, ht in enumerate(sh_headers, start=1):
            c = ws_sh.cell(2, ci, ht)
            c.font = hdr_font
            c.fill = hdr_fill
            c.alignment = Alignment(horizontal="center", vertical="center", wrap_text=True)
            c.border = border
        ws_sh.row_dimensions[2].height = 28

        sh_order = ["1/500", "1/30", "1/8"]
        eval_map = {
            "1/500": "KHÔNG PHÙ HỢP (quá tối trong trời âm u; Mean=32,9 DN, NIR quá thấp)",
            "1/30": "PHÙ HỢP NHẤT (dải sáng cân bằng, rõ chi tiết, 8/11 OK)",
            "1/8": "KHÔNG PHÙ HỢP (quá sáng, 4/10 ảnh cháy sáng chạm 3947 DN)",
        }
        r_sh = 3
        for sh_val in sh_order:
            g = df_l2[df_l2["exif_ExposureTime"].astype(str) == sh_val]
            if g.empty:
                continue
            n_ok = int((g["raw_trang_thai_phoi_sang"] == "OK").sum())
            n_w = int((g["raw_trang_thai_phoi_sang"] == "CANH_BAO_>80%").sum())
            n_s = int((g["raw_trang_thai_phoi_sang"] == "CHAY_SANG").sum())
            n_gerr = int((g["trang_thai_gps"] != "HOP_LE").sum())
            p99_g = g[["raw_bayer01_phan_vi_99", "raw_bayer10_phan_vi_99"]].max(axis=1)
            row_vals = [
                f"{sh_val} s",
                len(g),
                round(float(g["raw_trung_binh"].mean()), 1),
                round(float(g["raw_bayer00_phan_vi_99"].mean()), 0),
                round(float(p99_g.mean()), 0),
                round(float(g["raw_bayer11_phan_vi_99"].mean()), 0),
                round(float(g["raw_ty_le_ge_80pct"].max()), 2),
                round(float(g["raw_ty_le_bao_hoa_pct"].max()), 2),
                f"{n_ok} / {n_w} / {n_s}",
                n_gerr,
                eval_map.get(sh_val, ""),
            ]
            for ci, v in enumerate(row_vals, start=1):
                cell = ws_sh.cell(r_sh, ci, v)
                cell.font = bold_font if ci in (1, 11) else norm_font
                cell.border = border
                cell.alignment = Alignment(horizontal="left" if ci == 11 else "center", vertical="center", wrap_text=True)
                if ci == 11:
                    cell.fill = ok_fill if sh_val == "1/30" else err_fill
            ws_sh.row_dimensions[r_sh].height = 32
            r_sh += 1

        ws_sh.merge_cells(start_row=r_sh + 1, start_column=1, end_row=r_sh + 1, end_column=11)
        c_con = ws_sh.cell(
            r_sh + 1, 1,
            "Kết luận: Tùy thuộc vào điều kiện thời tiết mà sẽ có các thiết lập máy phù hợp khác nhau; trong lần chụp Lần 2 này, "
            "thiết lập máy phù hợp với thời tiết âm u, nhiều mây, không có nắng (26 °C) là Manual, ISO 100, tốc độ màn trập 1/30 s."
        )
        c_con.font = bold_font
        c_con.alignment = Alignment(horizontal="left", vertical="center", wrap_text=True)
        ws_sh.row_dimensions[r_sh + 1].height = 36

        for ci, w in enumerate([11, 9, 13, 13, 14, 13, 14, 15, 24, 10, 52], start=1):
            ws_sh.column_dimensions[openpyxl.utils.get_column_letter(ci)].width = w

    # Sắp xếp thứ tự sheet chuẩn gọn: Lần 1 (3 sheet) -> Lần 2 (3 sheet) -> Tổng hợp QC -> So sánh Shutter -> Kết luận
    desired_order = [
        "So sánh RAW và JPG lần 1",
        "EXIF_GPS lần 1",
        "RAW lần 1",
        "So sánh RAW và JPG lần chụp 2",
        "EXIF_GPS lần chụp 2",
        "RAW lần chụp 2",
        "Tong_hop_QC_Tat_ca",
        "So_sanh_Shutter_Lan2",
        "Kết luận",
    ]
    wb._sheets = [wb[n] for n in desired_order if n in wb.sheetnames] + [
        wb[n] for n in wb.sheetnames if n not in desired_order
    ]

    try:
        wb.save(xlsx_path)
        print(f"Updated Excel: {xlsx_path}")
    except PermissionError:
        print(f"[CẢNH BÁO] Không thể ghi đè {xlsx_path} vì file đang mở trong Excel. Đóng Excel rồi chạy lại script.")


# ---------------- Word Report Helpers ----------------
def set_run_tnr(run, size_pt=13, bold=False, italic=False, color=None):
    run.font.name = "Times New Roman"
    run.font.size = Pt(size_pt)
    run.bold = bold
    run.italic = italic
    if color is not None:
        run.font.color.rgb = color
    rPr = run._r.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rFonts.set(qn(attr), "Times New Roman")


def style_paragraph(p, size_pt=13, bold=False, align=WD_ALIGN_PARAGRAPH.JUSTIFY, space_before=0, space_after=6):
    p.alignment = align
    pf = p.paragraph_format
    pf.line_spacing = 1.5
    pf.space_before = Pt(space_before)
    pf.space_after = Pt(space_after)
    for run in p.runs:
        set_run_tnr(run, size_pt=size_pt, bold=bold)


def add_body_p(doc, text, bold_prefix=None, space_after=6):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(space_after)
    if bold_prefix:
        r1 = p.add_run(bold_prefix)
        set_run_tnr(r1, size_pt=13, bold=True)
    r2 = p.add_run(text)
    set_run_tnr(r2, size_pt=13, bold=False)
    return p


def add_bullet_p(doc, text, bold_prefix=None):
    p = doc.add_paragraph()
    p.alignment = WD_ALIGN_PARAGRAPH.JUSTIFY
    p.paragraph_format.line_spacing = 1.5
    p.paragraph_format.left_indent = Cm(0.8)
    p.paragraph_format.first_line_indent = Cm(-0.4)
    p.paragraph_format.space_before = Pt(0)
    p.paragraph_format.space_after = Pt(4)
    rb = p.add_run("• ")
    set_run_tnr(rb, size_pt=13, bold=True)
    if bold_prefix:
        r1 = p.add_run(bold_prefix)
        set_run_tnr(r1, size_pt=13, bold=True)
    r2 = p.add_run(text)
    set_run_tnr(r2, size_pt=13, bold=False)
    return p


def add_heading_numbered(doc, text, level=1):
    p = doc.add_heading(level=level)
    p.alignment = WD_ALIGN_PARAGRAPH.LEFT
    pf = p.paragraph_format
    pf.line_spacing = 1.5
    pf.keep_with_next = True
    if level == 1:
        pf.space_before = Pt(14)
        pf.space_after = Pt(6)
        size = 15
        color = RGBColor(0x1F, 0x4E, 0x78)
    elif level == 2:
        pf.space_before = Pt(10)
        pf.space_after = Pt(4)
        size = 14
        color = RGBColor(0x1F, 0x4E, 0x78)
    else:
        pf.space_before = Pt(8)
        pf.space_after = Pt(4)
        size = 13
        color = RGBColor(0x00, 0x00, 0x00)
    r = p.add_run(text)
    set_run_tnr(r, size_pt=size, bold=True, color=color)
    return p


def set_cell_shading(cell, hex_color):
    shading = parse_xml(f'<w:shd {nsdecls("w")} w:fill="{hex_color}"/>')
    cell._tc.get_or_add_tcPr().append(shading)


def set_table_borders(table):
    tblPr = table._tbl.tblPr
    borders = parse_xml(
        f'<w:tblBorders {nsdecls("w")}>'
        '<w:top w:val="single" w:sz="4" w:space="0" w:color="808080"/>'
        '<w:bottom w:val="single" w:sz="4" w:space="0" w:color="808080"/>'
        '<w:left w:val="single" w:sz="4" w:space="0" w:color="808080"/>'
        '<w:right w:val="single" w:sz="4" w:space="0" w:color="808080"/>'
        '<w:insideH w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>'
        '<w:insideV w:val="single" w:sz="4" w:space="0" w:color="BFBFBF"/>'
        "</w:tblBorders>"
    )
    tblPr.append(borders)


def add_formatted_table(doc, headers, rows, col_widths_cm=None, highlight_col=None):
    table = doc.add_table(rows=1 + len(rows), cols=len(headers))
    table.alignment = WD_TABLE_ALIGNMENT.CENTER
    table.autofit = False
    set_table_borders(table)

    # Header row
    hdr_row = table.rows[0]
    trPr = hdr_row._tr.get_or_add_trPr()
    trPr.append(parse_xml(f'<w:tblHeader {nsdecls("w")}/>'))
    for j, h in enumerate(headers):
        cell = hdr_row.cells[j]
        cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
        set_cell_shading(cell, "1F4E78")
        p = cell.paragraphs[0]
        p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.line_spacing = 1.5
        p.paragraph_format.space_before = Pt(2)
        p.paragraph_format.space_after = Pt(2)
        r = p.add_run(str(h))
        set_run_tnr(r, size_pt=13, bold=True, color=RGBColor(0xFF, 0xFF, 0xFF))
        if col_widths_cm:
            cell.width = Cm(col_widths_cm[j])

    # Data rows
    for i, row_data in enumerate(rows):
        row = table.rows[i + 1]
        trPr = row._tr.get_or_add_trPr()
        trPr.append(parse_xml(f'<w:cantSplit {nsdecls("w")}/>'))
        for j, val in enumerate(row_data):
            cell = row.cells[j]
            cell.vertical_alignment = WD_ALIGN_VERTICAL.CENTER
            txt = str(val)
            if highlight_col is not None and j == highlight_col:
                if "CHAY_SANG" in txt or "LỖI" in txt or "LOI_" in txt:
                    set_cell_shading(cell, "FCE4D6")
                elif "CANH_BAO" in txt:
                    set_cell_shading(cell, "FFF2CC")
                elif txt in ("OK", "Hợp lệ"):
                    set_cell_shading(cell, "E2EFDA")
            elif i % 2 == 1:
                set_cell_shading(cell, "F5F7FA")

            p = cell.paragraphs[0]
            p.alignment = WD_ALIGN_PARAGRAPH.LEFT if j in (0, 1) and len(headers) <= 4 else WD_ALIGN_PARAGRAPH.CENTER
            if len(headers) == 2:
                p.alignment = WD_ALIGN_PARAGRAPH.LEFT
            p.paragraph_format.line_spacing = 1.5
            p.paragraph_format.space_before = Pt(2)
            p.paragraph_format.space_after = Pt(2)
            r = p.add_run(txt)
            set_run_tnr(r, size_pt=13, bold=(j == 0 and len(headers) == 2))
            if col_widths_cm:
                cell.width = Cm(col_widths_cm[j])
    return table


def add_toc(doc, toc_entries):
    # Heading for TOC (not in Heading 1 so it doesn't duplicate itself in Word's auto TOC)
    p_title = doc.add_paragraph()
    p_title.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_title.paragraph_format.line_spacing = 1.5
    p_title.paragraph_format.space_before = Pt(6)
    p_title.paragraph_format.space_after = Pt(10)
    r_t = p_title.add_run("MỤC LỤC")
    set_run_tnr(r_t, size_pt=16, bold=True, color=RGBColor(0x1F, 0x4E, 0x78))

    # Native Word TOC field with pre-populated cached entries (Times New Roman 13 pt, 1.5 spacing)
    p_toc = doc.add_paragraph()
    p_toc.paragraph_format.line_spacing = 1.5
    p_toc.paragraph_format.space_after = Pt(6)

    fld_begin = OxmlElement("w:fldChar")
    fld_begin.set(qn("w:fldCharType"), "begin")
    instr = OxmlElement("w:instrText")
    instr.set(qn("xml:space"), "preserve")
    instr.text = ' TOC \\o "1-3" \\h \\z \\u '
    fld_sep = OxmlElement("w:fldChar")
    fld_sep.set(qn("w:fldCharType"), "separate")

    r_start = p_toc.add_run()
    set_run_tnr(r_start, size_pt=13)
    r_start._r.append(fld_begin)
    r_start._r.append(instr)
    r_start._r.append(fld_sep)

    for idx, (lvl, title) in enumerate(toc_entries):
        if idx > 0:
            p_item = doc.add_paragraph()
        else:
            p_item = p_toc
        p_item.paragraph_format.line_spacing = 1.5
        p_item.paragraph_format.space_before = Pt(0)
        p_item.paragraph_format.space_after = Pt(3)
        p_item.paragraph_format.left_indent = Cm(0.0 if lvl == 1 else (0.7 if lvl == 2 else 1.4))
        r = p_item.add_run(title)
        set_run_tnr(r, size_pt=13, bold=(lvl == 1))

    fld_end = OxmlElement("w:fldChar")
    fld_end.set(qn("w:fldCharType"), "end")
    r_end = p_item.add_run()
    set_run_tnr(r_end, size_pt=13)
    r_end._r.append(fld_end)

    p_note = doc.add_paragraph()
    p_note.paragraph_format.line_spacing = 1.5
    p_note.paragraph_format.space_before = Pt(6)
    p_note.paragraph_format.space_after = Pt(6)
    r_n = p_note.add_run("(Ghi chú: Mở bằng Microsoft Word và nhấn Update Field / F9 để tự động cập nhật số trang mục lục.)")
    set_run_tnr(r_n, size_pt=13, italic=True, color=RGBColor(0x59, 0x59, 0x59))


def add_page_number_footer(section):
    footer = section.footer
    p = footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p.paragraph_format.line_spacing = 1.5
    r1 = p.add_run("Trang ")
    set_run_tnr(r1, size_pt=13)
    fld1 = parse_xml(r'<w:fldSimple %s w:instr="PAGE"/>' % nsdecls("w"))
    p._p.append(fld1)
    r2 = p.add_run(" / ")
    set_run_tnr(r2, size_pt=13)
    fld2 = parse_xml(r'<w:fldSimple %s w:instr="NUMPAGES"/>' % nsdecls("w"))
    p._p.append(fld2)


def build_lab1_docx(df_s: pd.DataFrame, df_i: pd.DataFrame, df_l2: pd.DataFrame | None = None):
    doc = Document()

    # Enable auto-update fields on open in MS Word (for TOC & page numbers)
    settings = doc.settings.element
    update_fields = OxmlElement("w:updateFields")
    update_fields.set(qn("w:val"), "true")
    settings.append(update_fields)

    # Page setup: A4, margins 2.0 cm (left 2.5 cm)
    for sec in doc.sections:
        sec.page_width = Cm(21.0)
        sec.page_height = Cm(29.7)
        sec.top_margin = Cm(2.0)
        sec.bottom_margin = Cm(2.0)
        sec.left_margin = Cm(2.5)
        sec.right_margin = Cm(2.0)
        add_page_number_footer(sec)

    # Configure base styles: Times New Roman, >= 13pt, 1.5 line spacing
    normal = doc.styles["Normal"]
    normal.font.name = "Times New Roman"
    normal.font.size = Pt(13)
    normal.paragraph_format.line_spacing = 1.5
    rPr = normal.element.get_or_add_rPr()
    rFonts = rPr.find(qn("w:rFonts"))
    if rFonts is None:
        rFonts = OxmlElement("w:rFonts")
        rPr.insert(0, rFonts)
    for attr in ("w:ascii", "w:hAnsi", "w:cs", "w:eastAsia"):
        rFonts.set(qn(attr), "Times New Roman")

    for style_name, sz in [("Heading 1", 15), ("Heading 2", 14), ("Heading 3", 13)]:
        st = doc.styles[style_name]
        st.font.name = "Times New Roman"
        st.font.size = Pt(sz)
        st.font.bold = True
        st.paragraph_format.line_spacing = 1.5

    # ---------------- Title Block ----------------
    p_org = doc.add_paragraph()
    p_org.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_org.paragraph_format.line_spacing = 1.5
    r = p_org.add_run("DỰ ÁN THỰC TẬP AGRISCAN — HỆ THỐNG SÀNG LỌC CÂY TRỒNG BẤT THƯỜNG")
    set_run_tnr(r, size_pt=14, bold=True, color=RGBColor(0x1F, 0x4E, 0x78))

    p_t = doc.add_paragraph()
    p_t.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_t.paragraph_format.line_spacing = 1.5
    p_t.paragraph_format.space_before = Pt(18)
    p_t.paragraph_format.space_after = Pt(8)
    r = p_t.add_run("BÁO CÁO THỰC HÀNH LAB 1")
    set_run_tnr(r, size_pt=20, bold=True, color=RGBColor(0x1F, 0x4E, 0x78))

    p_sub = doc.add_paragraph()
    p_sub.alignment = WD_ALIGN_PARAGRAPH.CENTER
    p_sub.paragraph_format.line_spacing = 1.5
    p_sub.paragraph_format.space_after = Pt(18)
    r = p_sub.add_run("LÀM QUEN THIẾT BỊ CAMERA ĐA PHỔ MAPIR SURVEY3W RGN")
    set_run_tnr(r, size_pt=16, bold=True)

    n_l2 = len(df_l2) if df_l2 is not None else 0
    meta_rows = [
        ("Thiết bị thực nghiệm", "MAPIR Survey3W_RGN (cảm biến Sony IMX117 12 MP, ống kính 3,4 mm, f/2.8, bộ lọc RGN 660/550/850 nm)"),
        ("Địa điểm khảo sát", "Khu vực Đà Nẵng (tọa độ GPS thực tế ~16°04'39\"N – 16°04'41\"N, 108°12'46\"E – 108°12'47\"E)"),
        ("Đợt 1 (Lần 1 — 17/11/2026)", "30 cặp ảnh RAW + JPG (10 ảnh đơn + 20 intervalometer), 1/125 s, ISO 100, trời nắng trực tiếp (EXIF lệch giờ 01:24–01:53)"),
        ("Đợt 2 (Lần 2 — 16/12/2026)", f"{n_l2} cặp ảnh RAW + JPG thử nghiệm 3 tốc độ (1/500 s, 1/30 s, 1/8 s), ISO 100, đồng hồ đã chỉnh đúng giờ VN UTC+7 (08:34–09:36)"),
        ("Điều kiện thời tiết Lần 2", "Trời âm u, nhiều mây, không có nắng, nhiệt độ 26 °C"),
        ("Tài liệu đối chiếu", "06-Bai-lab-thuc-hanh.md, 04-Ke-hoach-16-tuan.md, KE-HOACH-KHAC-PHUC-TUAN-07.md, Ke_hoach_khac_phuc_AgriScan_Lab1-6_va_du_an.md"),
        ("Người hướng dẫn", "Thầy Đặng Đức — NTN Tech, Đà Nẵng"),
    ]
    add_formatted_table(doc, ["Thông tin chung", "Chi tiết thực tế"], meta_rows, col_widths_cm=[5.5, 11.0])

    doc.add_page_break()

    # ---------------- Table of Contents ----------------
    toc_entries = [
        (1, "1. GIỚI THIỆU VÀ MỤC TIÊU LAB 1"),
        (2, "1.1. Mục tiêu thực hành"),
        (2, "1.2. Thiết bị và điều kiện thực nghiệm"),
        (1, "2. QUY TRÌNH THỰC HIỆN VÀ PHƯƠNG PHÁP PHÂN TÍCH"),
        (2, "2.1. Quy trình thu thập dữ liệu"),
        (2, "2.2. Phương pháp giải mã RAW 12-bit và kiểm tra chất lượng (QC)"),
        (1, "3. KẾT QUẢ PHÂN TÍCH DỮ LIỆU THỰC TẾ"),
        (2, "3.1. So sánh định dạng RAW và JPG"),
        (2, "3.2. Phân tích thông số EXIF, GPS và đồng hồ camera"),
        (2, "3.3. Phân tích dải giá trị RAW 12-bit và hiện tượng cháy sáng (Lần 1 — 1/125 s)"),
        (2, "3.4. Đánh giá bộ 20 ảnh hẹn giờ (Intervalometer — Lần 1)"),
        (2, "3.5. Thử nghiệm dải tốc độ màn trập Lần 2 trong thời tiết âm u, nhiều mây (26 °C)"),
        (1, "4. KẾT LUẬN VỀ THIẾT LẬP CAMERA THEO ĐIỀU KIỆN THỜI TIẾT"),
        (2, "4.1. Ảnh hưởng của thời tiết và tốc độ màn trập đến giá trị DN"),
        (2, "4.2. Khuyến nghị thiết lập phơi sáng phù hợp và quy trình kiểm tra"),
        (1, "5. ĐỐI CHIẾU YÊU CẦU, HẠN CHẾ VÀ KẾ HOẠCH TIẾP THEO"),
        (2, "5.1. Các hạng mục đã hoàn thành và đã khắc phục"),
        (2, "5.2. Các phần còn thiếu và hạn chế trung thực của dữ liệu Lab 1"),
        (2, "5.3. Việc cần làm tiếp theo"),
    ]
    add_toc(doc, toc_entries)
    doc.add_page_break()

    # Compute real summary metrics
    df_all = pd.concat([df_s, df_i], ignore_index=True)
    jpg_mb_min = df_all["dung_luong_jpg_byte"].min() / (1024 * 1024)
    jpg_mb_max = df_all["dung_luong_jpg_byte"].max() / (1024 * 1024)
    n_sat_s = int((df_s["raw_trang_thai_phoi_sang"] == "CHAY_SANG").sum())
    n_warn_s = int((df_s["raw_trang_thai_phoi_sang"] == "CANH_BAO_>80%").sum())
    n_sat_i = int((df_i["raw_trang_thai_phoi_sang"] == "CHAY_SANG").sum())
    n_warn_i = int((df_i["raw_trang_thai_phoi_sang"] == "CANH_BAO_>80%").sum())
    n_gps_err = int((df_all["trang_thai_gps"] != "HOP_LE").sum())

    # ---------------- Section 1 ----------------
    add_heading_numbered(doc, "1. GIỚI THIỆU VÀ MỤC TIÊU LAB 1", level=1)
    add_heading_numbered(doc, "1.1. Mục tiêu thực hành", level=2)
    add_body_p(
        doc,
        "Lab 1 là bài thực hành mở đầu trong gói tài liệu dự án AgriScan (06-Bai-lab-thuc-hanh.md), "
        "nhằm giúp nhóm làm chủ thao tác vận hành camera đa phổ MAPIR Survey3W RGN, hiểu rõ cấu trúc "
        "dữ liệu ảnh thô 12-bit (RAW) so với ảnh nén 8-bit (JPG), kiểm tra khả năng gắn tọa độ địa lý "
        "(EXIF/GPS) và bước đầu đánh giá thiết lập phơi sáng phù hợp trong điều kiện ánh sáng ngoài trời tại Đà Nẵng.",
    )

    add_heading_numbered(doc, "1.2. Thiết bị và điều kiện thực nghiệm", level=2)
    add_bullet_p(doc, "Camera đa phổ MAPIR Survey3W_RGN (cảm biến Sony Exmor R IMX117, độ phân giải 4000 × 3000 pixel, ống kính góc rộng 3,4 mm, khẩu độ cố định f/2.8, bộ lọc gắn cứng RGN gồm Red 660 nm, Green 550 nm, NIR 850 nm).", "Thiết bị chính: ")
    add_bullet_p(doc, "Bộ thu GPS USB gắn ngoài kèm máy, thẻ nhớ microSD, pin Li-ion 1200 mAh và máy tính cài Python 3.14 cùng ExifTool 13.64.", "Phụ kiện & công cụ: ")
    add_bullet_p(doc, "Định dạng RAW + JPG, chế độ phơi sáng thủ công (ExposureMode = Manual), ISO cố định 100, tốc độ màn trập cố định 1/125 s cho toàn bộ 30 cặp ảnh.", "Thiết lập máy ảnh: ")
    add_bullet_p(doc, "Chụp cầm tay ngoài trời tại Đà Nẵng (không sử dụng drone, tuân thủ tuyệt đối quy định pháp luật tại 07-Ban-giao-thiet-bi.md).", "Phương thức thu thập: ")

    # ---------------- Section 2 ----------------
    add_heading_numbered(doc, "2. QUY TRÌNH THỰC HIỆN VÀ PHƯƠNG PHÁP PHÂN TÍCH", level=1)
    add_heading_numbered(doc, "2.1. Quy trình thu thập dữ liệu", level=2)
    add_body_p(
        doc,
        "Nhóm thực hiện tuần tự các bước theo yêu cầu Lab 1: lắp pin và thẻ nhớ, cấu hình định dạng RAW + JPG, "
        "tắt tự động phơi sáng (chuyển sang Manual với ISO 100 và 1/125 s), gắn bộ thu GPS ngoài trời và tiến hành chụp 2 bộ dữ liệu độc lập:",
    )
    add_bullet_p(doc, "10 cặp ảnh RAW + JPG chụp 10 đối tượng bề mặt khác nhau ngoài trời gồm: cát (cat), cây (cay), chậu cây (chaucay), cột bê tông (cotbetong), gạch hoa (gachhoa), nền đá (nenda), nhựa (nhua), ô tô (oto), trụ/cột (post) và sắt/kim loại (sat).", "Bộ 1 — Ảnh đơn (Single Shots): ")
    add_bullet_p(doc, "20 cặp ảnh RAW + JPG chụp liên tục khi đi bộ bằng chế độ hẹn giờ (intervalometer cấu hình 2 giây) để kiểm tra tính ổn định ghi thẻ và ghi tọa độ GPS theo chuỗi.", "Bộ 2 — Ảnh hẹn giờ (Intervalometer): ")

    add_heading_numbered(doc, "2.2. Phương pháp giải mã RAW 12-bit và kiểm tra chất lượng (QC)", level=2)
    add_body_p(
        doc,
        "Toàn bộ 30 cặp ảnh được xử lý tự động bằng script Python (Lab1/script/src/lab1_analyze.py). "
        "Do file .RAW của MAPIR Survey3 là luồng nhị phân 12-bit đóng gói (packed LSB-first, 2 pixel trong 3 byte, "
        "tổng dung lượng chính xác 18.000.000 byte cho ma trận 3000 × 4000), script tự giải mã sang ma trận 2D kiểu uint16 "
        "và tách 4 mặt phẳng Bayer (0,0), (0,1), (1,0), (1,1) kích thước 1500 × 2000 để thống kê [min, max, mean, P01, P99]. "
        "Các thông số EXIF/GPS được trích xuất từ file .JPG tương ứng qua ExifTool (có dự phòng Pillow).",
    )
    add_body_p(
        doc,
        "Sau nhận xét tuần 06 của thầy hướng dẫn, script đã được nâng cấp bổ sung hai cơ chế kiểm tra chất lượng tự động (QC): "
        "(1) Kiểm tra tỷ lệ pixel vượt 80% mức tối đa hiệu dụng (ngưỡng 3157,6 DN ứng với 80% trần cảm biến 3947 DN) và tỷ lệ pixel "
        "chạm trần bão hòa (≥ 3940 DN); (2) Kiểm tra tính hợp lệ của tọa độ GPS để tự động phát hiện các ảnh lỗi kinh độ về 0° hoặc nằm ngoài lãnh thổ Việt Nam.",
    )

    # ---------------- Section 3 ----------------
    add_heading_numbered(doc, "3. KẾT QUẢ PHÂN TÍCH DỮ LIỆU THỰC TẾ", level=1)

    add_heading_numbered(doc, "3.1. So sánh định dạng RAW và JPG", level=2)
    add_body_p(
        doc,
        "Bảng 1 tổng hợp sự khác biệt đo được trên toàn bộ 30 cặp ảnh thực tế của Lab 1 giữa file RAW gốc và file JPG kèm theo.",
    )
    cmp_rows = [
        ("Dung lượng file", "Cố định 18.000.000 byte (17,17 MB)", f"Dao động {jpg_mb_min:.2f} – {jpg_mb_max:.2f} MB (nhẹ hơn ~4,5–5,7 lần)"),
        ("Kích thước ma trận", "(3000, 4000) — ma trận 2D Bayer mosaic", "(3000, 4000, 3) — ảnh màu 3 kênh đã demosaic"),
        ("Kiểu dữ liệu & độ sâu bit", "uint16, 12-bit (dải lý thuyết 0–4095, trần thực tế 3947–3948 DN)", "uint8, 8-bit/kênh (dải 0–255)"),
        ("Nén dữ liệu", "Không nén, giữ nguyên tín hiệu điện tử thô (DN)", "Nén JPEG có mất mát thông tin, đã qua xử lý màu"),
        ("Metadata EXIF / GPS", "Không nhúng EXIF tiêu chuẩn trong luồng nhị phân .RAW", "Chứa đầy đủ EXIF (Model, ISO, Shutter, DateTime, GPS)"),
        ("Vai trò trong dự án", "Bắt buộc dùng cho hiệu chỉnh bức xạ và tính chỉ số thực vật", "Chỉ dùng xem nhanh tại hiện trường và đọc EXIF/GPS"),
    ]
    add_formatted_table(doc, ["Tiêu chí so sánh", "Định dạng RAW (.RAW)", "Định dạng JPG (.JPG)"], cmp_rows, col_widths_cm=[4.2, 6.2, 6.1])

    add_heading_numbered(doc, "3.2. Phân tích thông số EXIF, GPS và đồng hồ camera", level=2)
    add_body_p(
        doc,
        "Kết quả trích xuất EXIF trên cả 30 file JPG xác nhận: toàn bộ 30/30 ảnh đều khóa đúng chế độ Manual, ISO 100, "
        "tốc độ màn trập 1/125 s, khẩu độ f/2.8. Tuy nhiên, kiểm tra chi tiết đã phát hiện 3 bất thường thực tế quan trọng:",
    )
    add_bullet_p(
        doc,
        f"Trong 30 ảnh, có 28 ảnh ghi nhận tọa độ hợp lệ tại khu vực Đà Nẵng (xấp xỉ 16°04'39\"N, 108°12'46\"E), nhưng có đúng {n_gps_err}/20 ảnh "
        "trong bộ intervalometer bị lỗi kinh độ GPS về gần/bằng 0° (chi tiết ở Bảng 2). Nguyên nhân là bộ thu GPS USB bị nhiễu hoặc mất khóa vệ tinh tạm thời khi di chuyển, thậm chí làm hỏng ký tự bán cầu (từ 'E' thành 'N' hoặc 'A').",
        "Lỗi kinh độ GPS ≈ 0° (2/30 ảnh): ",
    )
    add_bullet_p(
        doc,
        "Các ảnh ghi nhận độ cao GPS bị âm (ví dụ 18,4 m Below Sea Level dù chụp trên mặt đất tại Đà Nẵng). Hiện tượng này khớp với đặc tính kỹ thuật nêu trong 02-Kien-thuc-nen-tang.md: bộ thu GPS USB kèm Survey3 không có cảm biến áp suất nên sai số độ cao lớn.",
        "Sai số độ cao GPS: ",
    )
    add_bullet_p(
        doc,
        "EXIF DateTimeOriginal của 30 ảnh ghi trong khoảng 2026:11:17 01:24:02 đến 01:53:48 (rạng sáng), trong khi thực tế chụp ngoài trời nắng ban ngày. Điều này cho thấy đồng hồ nội bộ của camera chưa được chỉnh về giờ Việt Nam (UTC+7).",
        "Lệch đồng hồ camera: ",
    )

    gps_rows = [
        ("2026_1117_015252_012.JPG", "2026:11:17 01:52:52", "16 deg 4' 39.54\" N", "0 deg 1' 51.60\" N", "LOI_GPS_KINH_DO_0"),
        ("2026_1117_015320_026.JPG", "2026:11:17 01:53:20", "16 deg 4' 39.31\" N", "0 deg 0' 0.00\" A", "LOI_GPS_KINH_DO_0"),
    ]
    add_body_p(doc, "Bảng 2 liệt kê chính xác 2 ảnh gặp lỗi kinh độ GPS trong bộ dữ liệu Lab 1:", space_after=4)
    add_formatted_table(doc, ["Tên file JPG", "EXIF Time", "Vĩ độ (Lat)", "Kinh độ (Lon)", "Trạng thái QC"], gps_rows, col_widths_cm=[4.2, 3.2, 3.0, 3.0, 3.1], highlight_col=4)

    add_heading_numbered(doc, "3.3. Phân tích dải giá trị RAW 12-bit và hiện tượng cháy sáng", level=2)
    add_body_p(
        doc,
        f"Phân tích ma trận RAW 12-bit trên 10 ảnh đơn (Bảng 3) cho thấy tình trạng quá phơi sáng (cháy sáng) nghiêm trọng dưới nắng trực tiếp với thiết lập 1/125 s, ISO 100: "
        f"có {n_sat_s}/10 ảnh bị gắn cờ CHAY_SANG, {n_warn_s}/10 ảnh vượt ngưỡng cảnh báo 80% (3158 DN) và chỉ 2/10 ảnh đạt trạng thái OK (cay, nenda). "
        "Đặc biệt, 4 ảnh đơn có phân vị P99 chạm đúng trần bão hòa cảm biến 3947 DN gồm chaucay (4,52% pixel bão hòa), cotbetong (10,28%), oto (2,81%) và post (1,44%).",
    )

    single_rows = []
    for _, r in df_s.iterrows():
        short_name = str(r["ma_anh"]).replace("2026_1117_lab1_", "")
        single_rows.append([
            short_name,
            f"{int(r['raw_min'])} – {int(r['raw_max'])}",
            f"{r['raw_trung_binh']:.1f}",
            f"{int(r['raw_phan_vi_99'])}",
            f"{r['raw_ty_le_ge_80pct']:.2f}%",
            f"{r['raw_ty_le_bao_hoa_pct']:.2f}%",
            str(r["raw_trang_thai_phoi_sang"]),
        ])
    add_body_p(doc, "Bảng 3 — Thống kê giá trị RAW 12-bit và kiểm tra cháy sáng của 10 ảnh đơn (ISO 100, 1/125 s):", space_after=4)
    add_formatted_table(
        doc,
        ["Mẫu vật", "Min – Max", "Mean", "P99", ">= 80%", "Bão hòa", "QC Phơi sáng"],
        single_rows,
        col_widths_cm=[2.5, 2.5, 2.0, 1.8, 2.2, 2.2, 3.3],
        highlight_col=6,
    )

    add_body_p(
        doc,
        "Chi tiết phân vị P99 theo từng kênh phổ riêng biệt (P99 Red – B00, P99 Green – B01/10, P99 NIR – B11) "
        "kèm Shutter, ISO, tọa độ GPS và trạng thái QC cho toàn bộ ảnh Lần 1 và Lần 2 được tổng hợp tại sheet Tong_hop_QC_Tat_ca trong file Lab1.xlsx.",
    )

    add_heading_numbered(doc, "3.4. Đánh giá bộ 20 ảnh hẹn giờ (Intervalometer)", level=2)
    add_body_p(
        doc,
        f"Trong 20 ảnh chụp liên tục bằng chế độ intervalometer (từ 01:52:32 đến 01:53:48), có {n_sat_i}/20 ảnh đầu chuỗi "
        "(002, 004, 006, 008, 010, 014) bị CHAY_SANG (tỷ lệ bão hòa 0,57% – 1,03%, riêng ảnh 010 có P99 = 3947 DN) khi đi qua vùng nắng gắt; "
        f"{n_warn_i}/20 ảnh ở mức CANH_BAO_>80% (012, 016); 12/20 ảnh sau chuỗi (018 đến 040) đạt OK khi di chuyển vào vùng ánh sáng dịu/bóng râm hơn (P99 giảm từ 3947 DN xuống 1251–2488 DN).",
    )
    add_body_p(
        doc,
        "Một phát hiện thực tế quan trọng từ chuỗi EXIF: mặc dù cấu hình hẹn giờ là 2 giây, khoảng thời gian thực tế giữa mọi cặp ảnh liên tiếp "
        "trong cả 20 ảnh đều đúng bằng 4 giây (01:52:32 → 01:52:36 → 01:52:40 → ... → 01:53:48). Nguyên nhân là tốc độ ghi file RAW + JPG của Survey3 "
        "mất khoảng 2,75 giây/ảnh (theo 02-Kien-thuc-nen-tang.md), nên máy không thể chụp kịp chu kỳ 2 giây. Con số thực tế 4 giây/ảnh này cần được dùng khi tính tốc độ đi bộ để đảm bảo overlap 80% ở Lab 5.",
    )

    # ---------------- Section 3.5 (Lan2 multi-shutter in overcast 26°C) ----------------
    if df_l2 is not None and not df_l2.empty:
        add_heading_numbered(doc, "3.5. Thử nghiệm dải tốc độ màn trập Lần 2 trong thời tiết âm u, nhiều mây (26 °C)", level=2)
        add_body_p(
            doc,
            f"Ngày 16/12/2026 (sau khi đã chỉnh đồng hồ camera về đúng giờ Việt Nam UTC+7), nhóm tiến hành chụp bổ sung Lần 2 gồm {len(df_l2)} cặp ảnh RAW + JPG "
            "trong điều kiện thời tiết thực tế: trời âm u, nhiều mây, không có nắng, nhiệt độ 26 °C. Nhóm giữ cố định chế độ Manual, ISO 100, khẩu độ f/2.8 "
            "và thử nghiệm 3 mức tốc độ màn trập khác nhau (1/500 s, 1/30 s, 1/8 s) để đánh giá trực tiếp ảnh hưởng của tốc độ màn trập đến giá trị DN. "
            "Bảng 4 tổng hợp kết quả đo trực tiếp từ file RAW 12-bit (chi tiết từng ảnh xem tại các sheet Lần chụp 2, Tong_hop_QC_Tat_ca và So_sanh_Shutter_Lan2 trong Lab1.xlsx):",
        )
        l2_tbl_rows = []
        for sh_val, label_eval in [
            ("1/500", "Quá tối (tín hiệu yếu)"),
            ("1/30", "PHÙ HỢP NHẤT (âm u)"),
            ("1/8", "Quá sáng (CHAY_SANG)"),
        ]:
            g = df_l2[df_l2["exif_ExposureTime"].astype(str) == sh_val]
            if g.empty:
                continue
            n_ok = int((g["raw_trang_thai_phoi_sang"] == "OK").sum())
            n_w = int((g["raw_trang_thai_phoi_sang"] == "CANH_BAO_>80%").sum())
            n_s = int((g["raw_trang_thai_phoi_sang"] == "CHAY_SANG").sum())
            p99_g = g[["raw_bayer01_phan_vi_99", "raw_bayer10_phan_vi_99"]].max(axis=1)
            l2_tbl_rows.append([
                f"{sh_val} s",
                str(len(g)),
                f"{g['raw_trung_binh'].mean():.1f}",
                f"{g['raw_bayer00_phan_vi_99'].mean():.0f} / {p99_g.mean():.0f} / {g['raw_bayer11_phan_vi_99'].mean():.0f}",
                f"{g['raw_ty_le_ge_80pct'].max():.2f}%",
                f"{n_ok}/{n_w}/{n_s}",
                label_eval,
            ])
        add_formatted_table(
            doc,
            ["Shutter", "Số ảnh", "Mean DN", "P99 TB (R/G/NIR)", "Max >=80%", "OK/CB/Cháy", "Đánh giá"],
            l2_tbl_rows,
            col_widths_cm=[1.9, 1.5, 2.0, 3.6, 2.1, 2.3, 3.1],
            highlight_col=6,
        )
        n_l2_gps_err = int((df_l2["trang_thai_gps"] != "HOP_LE").sum())
        add_body_p(
            doc,
            f"Về GPS trong Lần 2: {len(df_l2) - n_l2_gps_err}/{len(df_l2)} ảnh ghi nhận tọa độ hợp lệ tại Đà Nẵng (~16°04'40\"N, 108°12'47\"E); "
            f"có {n_l2_gps_err} ảnh lỗi GPS = 0° (2026_1216_083446_001 do chụp thử sớm chưa khóa vệ tinh và 2026_1216_093534_053 ghi kinh độ 0 deg 0' 0.00\" 1). "
            "Điều này khẳng định thêm rằng lỗi mất khóa GPS tức thời có thể lặp lại khi di chuyển nên bắt buộc phải có bước kiểm tra GPS tự động trong pipeline.",
            space_after=6,
        )

    # ---------------- Section 4 ----------------
    add_heading_numbered(doc, "4. KẾT LUẬN VỀ THIẾT LẬP CAMERA THEO ĐIỀU KIỆN THỜI TIẾT", level=1)
    add_heading_numbered(doc, "4.1. Ảnh hưởng của thời tiết và tốc độ màn trập đến giá trị DN", level=2)
    add_body_p(
        doc,
        "So sánh dữ liệu thực nghiệm giữa Lần 1 (trời nắng trực tiếp Đà Nẵng, 1/125 s, ISO 100) và Lần 2 (trời âm u, nhiều mây, không có nắng, nhiệt độ 26 °C, "
        "thử 3 mức 1/500 s, 1/30 s, 1/8 s ở ISO 100) cho thấy rõ mối quan hệ vật lý giữa ánh sáng môi trường, tốc độ màn trập và giá trị DN:",
    )
    add_bullet_p(
        doc,
        "Ở Lần 1 (trời nắng trực tiếp), thiết lập 1/125 s, ISO 100 gây cháy sáng nghiêm trọng: 11/30 ảnh (36,7%) bị bão hòa chạm trần 3947 DN và 16/30 ảnh (53,3%) vượt ngưỡng an toàn 80%. "
        "Nếu giữ 1/125 s khi chụp ngoài nắng có tấm tham chiếu trắng, tấm trắng chắc chắn bị cắt ngọn bão hòa, làm hỏng phép chia chuẩn hóa.",
        "Vì sao 1/125 s, ISO 100 bị cháy sáng khi trời nắng: ",
    )
    add_bullet_p(
        doc,
        "Khi giữ cố định khẩu độ f/2.8 và ISO 100 (Manual), giá trị DN tỷ lệ thuận gần tuyến tính với thời gian phơi sáng. "
        "Dữ liệu Lần 2 (trời âm u 26 °C) chứng minh trực tiếp: khi tăng thời gian phơi sáng từ 1/500 s → 1/30 s (~16,7×) → 1/8 s (~62,5×), "
        "giá trị Mean DN toàn ảnh tăng tương ứng từ 32,9 DN → 405,8 DN → 1328,1 DN; ở 1/500 s ảnh quá tối (P99 NIR chỉ 97 DN, dễ nhiễu), còn ở 1/8 s có tới 4/10 ảnh bị cháy sáng chạm trần 3947 DN.",
        "Tốc độ màn trập ảnh hưởng thế nào đến DN: ",
    )
    add_bullet_p(
        doc,
        "Tấm tham chiếu trắng là vùng có hệ số phản xạ cao nhất trong khung hình và nằm ở mẫu số của công thức chuẩn hóa phản xạ tương đối (Phương án B). "
        "Nếu tấm trắng bị cháy sáng (chạm trần 3947 DN) hoặc vượt 80% mức tối đa trên bất kỳ kênh nào (Red, Green, NIR), phép chia chuẩn hóa sẽ sai hoàn toàn — do đó bắt buộc chạy script kiểm tra RAW tấm trắng dưới 80% trước mỗi phiên chụp chính thức.",
        "Vì sao phải kiểm tra tấm trắng trước phiên chụp: ",
    )

    add_heading_numbered(doc, "4.2. Khuyến nghị thiết lập phơi sáng phù hợp và quy trình kiểm tra", level=2)
    add_body_p(
        doc,
        "Tùy thuộc vào điều kiện thời tiết mà sẽ có các thiết lập máy phù hợp khác nhau; trong lần chụp bổ sung này (Lần 2, ngày 16/12/2026), "
        "thiết lập máy phù hợp với thời tiết âm u, nhiều mây, không có nắng (nhiệt độ 26 °C) là chế độ Manual, ISO 100, khẩu độ f/2.8, "
        "tốc độ màn trập 1/30 s (đạt dải sáng cân bằng với Mean = 405,8 DN, P99 trung bình R/G/NIR = 1561 / 1801 / 1092 DN, 8/11 ảnh OK; "
        "có thể nâng nhẹ lên 1/60 s nếu trong khung hình có tấm trắng tự chế để giữ chắc chắn dưới ngưỡng 80%).",
    )
    add_bullet_p(doc, "Giữ cố định định dạng RAW + JPG, chế độ phơi sáng thủ công (Manual) và ISO 100 để giảm nhiễu cảm biến.", "Thông số giữ nguyên: ")
    add_bullet_p(doc, "Khi trời nắng trực tiếp tại Đà Nẵng (như điều kiện Lần 1), KHÔNG dùng 1/30 s hay 1/125 s mà phải tăng tốc độ màn trập lên dải nhanh hơn (thử nghiệm 1/250 s, 1/500 s, 1/1000 s, 1/2000 s vào nắng trưa 11h–12h trong đợt làm lại Lab 2B) và chỉ chốt tốc độ sau khi đo RAW tấm trắng < 80% cả 3 kênh.", "Khi chuyển sang điều kiện trời nắng gắt: ")
    add_bullet_p(doc, "Tuân thủ tuyệt đối Phương án B — Bước 2 (06-Bai-lab-thuc-hanh.md): trước mọi phiên chụp chính thức ở bất kỳ thời tiết nào, bắt buộc chép ảnh RAW thử nghiệm vào máy tính và chạy script kiểm tra tấm trắng < 80% mức tối đa (~3158 DN) trên cả 3 kênh Red, Green, NIR.", "Quy trình kiểm tra bắt buộc: ")
    add_bullet_p(doc, "Giữ cố định đồng hồ camera đã chỉnh đúng giờ Việt Nam (UTC+7); đợi bộ thu GPS khóa vệ tinh ngoài trời thoáng và luôn chạy script lọc các ảnh lỗi kinh độ 0°.", "Quản lý EXIF & GPS: ")

    # ---------------- Section 5 ----------------
    add_heading_numbered(doc, "5. ĐỐI CHIẾU YÊU CẦU, HẠN CHẾ VÀ KẾ HOẠCH TIẾP THEO", level=1)
    add_heading_numbered(doc, "5.1. Các hạng mục đã hoàn thành và đã khắc phục", level=2)
    add_bullet_p(doc, "Đã thu thập đủ 30 cặp ảnh RAW + JPG (10 ảnh đơn + 20 ảnh intervalometer) với ISO và tốc độ màn trập khóa cố định.", "Thu thập dữ liệu: ")
    add_bullet_p(doc, "Đã xây dựng và nâng cấp script lab1_analyze.py tự giải mã RAW 12-bit, thống kê từng mặt phẳng Bayer, đọc EXIF/GPS, tự động cảnh báo cháy sáng (ngưỡng 80% & bão hòa) và phát hiện lỗi kinh độ GPS = 0°.", "Mã nguồn phân tích: ")
    add_bullet_p(doc, "Đã cập nhật file Lab1.xlsx gồm 9 sheet chuẩn: 3 sheet Lần 1 (So sánh RAW và JPG lần 1, EXIF_GPS lần 1, RAW lần 1), 3 sheet Lần chụp 2 (So sánh RAW và JPG lần chụp 2, EXIF_GPS lần chụp 2, RAW lần chụp 2), Tong_hop_QC_Tat_ca (62 ảnh), So_sanh_Shutter_Lan2 và Kết luận.", "Cập nhật bảng số liệu: ")
    add_bullet_p(doc, "Hoàn thiện báo cáo Word Lab 1 chuẩn định dạng, 100% số liệu truy ngược trực tiếp từ file CSV và RAW gốc.", "Báo cáo tổng hợp: ")
    if df_l2 is not None and not df_l2.empty:
        add_bullet_p(
            doc,
            f"Đã chụp bổ sung Lần 2 ({len(df_l2)} cặp RAW+JPG trong data/Lan2/ ngày 16/12/2026, thời tiết âm u, nhiều mây, không có nắng, 26 °C) "
            "với 3 mức tốc độ màn trập (1/500 s, 1/30 s, 1/8 s ở ISO 100), xác minh đồng hồ camera đã chỉnh đúng giờ Việt Nam UTC+7 (08:34–09:36) "
            "và xác định thiết lập phù hợp cho điều kiện trời âm u, nhiều mây là 1/30 s, ISO 100.",
            "Chụp thử nghiệm đa tốc độ màn trập & sửa đồng hồ UTC+7 (Lần 2): ",
        )

    add_heading_numbered(doc, "5.2. Các phần còn thiếu và hạn chế trung thực của dữ liệu Lab 1", level=2)
    add_bullet_p(doc, "Lần 2 đã thử nghiệm được 3 tốc độ màn trập (1/500 s, 1/30 s, 1/8 s) nhưng diễn ra trong điều kiện trời âm u, nhiều mây (26 °C), chưa có dữ liệu thử nghiệm nhiều tốc độ màn trập trong điều kiện nắng trưa gắt (11h–12h).", "Chưa có dải thử tốc độ dưới nắng trưa gắt: ")
    add_bullet_p(doc, "Bộ ảnh Lab 1 chưa có nhật ký hiện trường chi tiết theo từng ảnh (thời tiết, góc nắng, độ cao cầm tay) và đồng hồ EXIF bị lệch về khung 01:24–01:53.", "Thiếu nhật ký chi tiết & lệch giờ: ")
    add_bullet_p(doc, "Trong bộ 10 ảnh đơn có các vật thể cát, cây, chậu cây, cột bê tông, gạch hoa, nền đá, nhựa, ô tô, trụ, sắt — chưa có mẫu vải màu riêng như gợi ý trong đề bài 06-Bai-lab-thuc-hanh.md.", "Thiếu mẫu vải màu trong 10 ảnh đơn: ")
    add_bullet_p(doc, "Mã nguồn Lab 1 trước đây đang đóng gói trong file nén script.rar trên Drive thay vì đẩy trực tiếp lên repo Git chung của nhóm.", "Chưa đưa lên Git: ")

    add_heading_numbered(doc, "5.3. Việc cần làm tiếp theo", level=2)
    add_bullet_p(doc, "Đã hoàn thành chỉnh đồng hồ camera MAPIR Survey3 về giờ Việt Nam (UTC+7) và xác minh qua EXIF ảnh Lần 2 (2026:12:16 08:34:47); tiếp tục giữ cố định cho toàn bộ kỳ thực tập và đợi GPS khóa vệ tinh ngoài trời thoáng trước khi chụp chính thức.", "Bước 1 — Đồng hồ camera & GPS (đã sửa giờ UTC+7): ")
    add_bullet_p(doc, "Thực hiện chụp thử dải tốc độ màn trập (1/250, 1/500, 1/1000, 1/2000 s ở ISO 100) ngoài nắng trưa 11h–12h (kết hợp kế hoạch làm lại Lab 2B), dùng script RAW chọn mức tốc độ để tấm trắng < 80% cả 3 kênh (hiện nhóm đang dùng tạm bìa foam trắng mặt giấy mờ 4 mm, 37×37 cm kèm tấm xám A4 in màu #808080; ưu tiên nâng cấp sang tấm PTFE trắng mờ ≥ 3 mm) và cập nhật con số chốt vào kết luận thiết lập máy.", "Bước 2 — Chốt tốc độ màn trập ngoài nắng: ")
    add_bullet_p(doc, "Đưa toàn bộ script Lab 1 (lab1_analyze.py, generate_lab1_report.py, requirements.txt, README.md) cùng các file CSV/báo cáo nhẹ vào thư mục /labs/lab1/ trên repo Git chung (không commit file .RAW/.JPG nặng và xóa phụ thuộc file script.rar).", "Bước 3 — Đưa mã nguồn lên Git: ")
    add_bullet_p(doc, "Tích hợp hàm kiểm tra lỗi GPS kinh độ 0° và cảnh báo cháy sáng từ lab1_analyze.py vào công cụ nhập dữ liệu thẻ SD (M1.3) mà nhóm C đang hỗ trợ nhóm A xây dựng trong tuần 07.", "Bước 4 — Tái sử dụng cho M1.3: ")

    out_docx = LAB1_ROOT / "Bao_cao_Lab1_Lam_quen_thiet_bi.docx"
    doc.save(out_docx)
    print(f"Generated Word report: {out_docx}")


def main():
    df_s, df_i, df_l2 = load_real_data()
    update_lab1_excel(df_s, df_i, df_l2)
    build_lab1_docx(df_s, df_i, df_l2)


if __name__ == "__main__":
    main()
