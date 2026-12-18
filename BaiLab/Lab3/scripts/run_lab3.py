"""Script chạy trọn gói (All-in-One) cho bài thực hành Lab 3: Cây thật vs cây giả (Phương án B).

Chỉ cần chạy một lệnh duy nhất:
    python lab3/scripts/run_lab3.py

Script sẽ tự động:
1. Giải mã trực tiếp toàn bộ 7 file RAW 12-bit (18 MB/file) của camera MAPIR Survey3W (RGN) trong `lab3/Anh_lab3`.
2. Kiểm tra cháy sáng (saturation) và chuẩn hóa phản xạ tương đối theo tấm tham chiếu tự chế (Phương án B).
3. Tính NDVI tương đối, GNDVI tương đối, SAVI tương đối trực tiếp từ mảng điểm ảnh 12-bit của từng vật thể.
4. Xuất 4 hình minh họa (ảnh so sánh RGB vs NDVI, sơ đồ vùng lấy mẫu ROI, biểu đồ cột NDVI & phổ phản xạ, biểu đồ kiểm tra cháy sáng RAW).
5. Xuất file dữ liệu JSON, CSV, file Bảng số liệu Excel (`Bao_cao_so_lieu_Lab3.xlsx`) và Báo cáo Word hoàn chỉnh (`Bao_cao_Lab3_Cay_that_vs_Cay_gia.docx`).
"""
from __future__ import annotations

import argparse
import sys
from pathlib import Path

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from analyze_lab3 import run_analysis
from generate_reports import build_excel_report, build_word_report


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Chạy toàn bộ pipeline phân tích và xuất báo cáo Lab 3 (Phương án B)"
    )
    parser.add_argument(
        "--config",
        type=str,
        default=str(SCRIPT_DIR.parent / "config" / "lab3_config.json"),
        help="Đường dẫn tới file cấu hình JSON của Lab 3",
    )
    args = parser.parse_args()
    config_path = Path(args.config).resolve()

    print("=" * 88)
    print("BẮT ĐẦU CHẠY PIPELINE LAB 3 — CÂY THẬT VS CÂY GIẢ (PHƯƠNG ÁN B: TẤM THAM CHIẾU TỰ CHẾ)")
    print("=" * 88)
    print(f"1. Đọc cấu hình và giải mã dữ liệu RAW 12-bit từ: {config_path}")
    results = run_analysis(config_path)

    import json
    with open(config_path, "r", encoding="utf-8") as f:
        cfg_raw = json.load(f)
    out_dir = (config_path.parent.parent / cfg_raw.get("output_dir", "output")).resolve()
    excel_path = out_dir / cfg_raw.get("report_excel_name", "Bao_cao_so_lieu_Lab3.xlsx")
    word_path = out_dir / cfg_raw.get("report_word_name", "Bao_cao_Lab3_Cay_that_vs_Cay_gia.docx")

    print(f"2. Xuất bảng số liệu Excel (Times New Roman): {excel_path}")
    build_excel_report(results, excel_path)

    print(f"3. Xuất báo cáo Word (Times New Roman):       {word_path}")
    build_word_report(results, word_path)

    print("\n" + "-" * 88)
    print("BẢNG TÓM TẮT KẾT QUẢ NDVI TƯƠNG ĐỐI (TÍNH TRỰC TIẾP TỪ DỮ LIỆU RAW 12-BIT)")
    print("-" * 88)
    print(f"{'STT':<4} | {'Vật thể thí nghiệm':<40} | {'Ảnh':<7} | {'NDVI_thô':>9} | {'NDVI_tđ':>9} | {'SD':>6}")
    print("-" * 88)
    for idx, r in enumerate(results["summary_objects"], 1):
        print(
            f"{idx:<4} | {r['label']:<40} | {r['source_image']:<7} | "
            f"{r['ndvi_raw_mean']:>+9.4f} | {r['ndvi_rel_mean']:>+9.4f} | {r['ndvi_rel_std']:>6.4f}"
        )
    print("-" * 88)

    # Mọi con số dưới đây đều lấy động 100% từ kết quả tính toán thực tế trên file RAW
    chk = results["criteria_checks"]
    by_key = {r["obj_key"]: r for r in results["summary_objects"]}
    v_fresh = by_key["la_tuoi"]["ndvi_rel_mean"]
    v_dry = by_key["la_kho"]["ndvi_rel_mean"]
    v_fake = by_key["cay_nhua"]["ndvi_rel_mean"]
    v_card = by_key["bia_xanh"]["ndvi_rel_mean"]
    v_soil = by_key["dat"]["ndvi_rel_mean"] if "dat" in by_key else None
    v_tile = by_key["nen_gach"]["ndvi_rel_mean"]
    v_gray = by_key["tui_xam"]["ndvi_rel_mean"]

    ref_str = (
        f"Đất ({v_soil:+.4f}, |Δ| = {chk['diff_fake_soil']:.4f})"
        if v_soil is not None
        else f"Nền gạch ({v_tile:+.4f}, |Δ| = {chk['diff_fake_soil']:.4f}; mẫu Đất trên lab3_05 bị loại do cháy sáng)"
    )
    dk = results["dark_level"]
    print(
        f"Đánh giá tiêu chí nội bộ Phương án B (dark={dk.get('mode')}: R={dk['red']:.1f}/G={dk['green']:.1f}/NIR={dk['nir']:.1f} DN, chuẩn hóa theo Tấm trắng):\n"
        f"  - Lá cây tươi ({v_fresh:+.4f}) > Lá cây khô ({v_dry:+.4f}) "
        f"với khoảng cách Δ = {chk['gap_fresh_dry']:+.4f} (ngưỡng nội bộ >= 0.10)\n"
        f"  - Lá cây tươi ({v_fresh:+.4f}) > Cây nhựa giả ({v_fake:+.4f}) "
        f"với khoảng cách Δ = {chk['gap_fresh_fake']:+.4f} (ngưỡng nội bộ >= 0.10)\n"
        f"  - Cây nhựa giả ({v_fake:+.4f}) nằm sát {ref_str} "
        f"& Bìa xanh lá ({v_card:+.4f}) nằm sát Vật xám ({v_gray:+.4f}, |Δ| = {chk['diff_card_gray']:.4f})\n"
        f"  - Lưu ý: Khoảng cách Lá tươi vs Túi vải xám = {chk['gap_fresh_gray']:+.4f} còn hẹp (xem thêm M2.6 experimental).\n"
        f"  => TỔNG HỢP PHƯƠNG ÁN B: {'ĐẠT thứ tự & phân nhóm Phương án B (biên độ còn hẹp do crosstalk RGN & tấm foam)' if chk['overall_pass'] else 'KHÔNG ĐẠT'}"
    )
    print("=" * 88)


if __name__ == "__main__":
    main()
