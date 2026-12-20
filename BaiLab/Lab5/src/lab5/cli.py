"""CLI 1 lệnh cho dự án Lab 5 — Mini-survey, chuẩn hóa Phương án B, ghép ODM và bản đồ NDVI tương đối."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional

from . import calibrate, ndvi_map, odm_helper, planner, qc, report


def _load_cfg(root: Path, cfg_path: Optional[Path] = None) -> dict:
    p = cfg_path or (root / "config" / "lab5_config.json")
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="lab5", description="AgriScan Lab 5 — Mini-survey & Orthomosaic pipeline (Phương án B)")
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2], help="Thư mục gốc Lab5/")
    ap.add_argument("--config", type=Path, default=None, help="Đường dẫn file lab5_config.json")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_plan = sub.add_parser("plan", help="Tính lưới đi bộ (GSD, bước chụp 80%%, khoảng cách đường 75%%, tốc độ đi bộ)")
    p_plan.add_argument("--height", type=float, default=None, help="Độ cao sào thực tế (m)")
    p_plan.add_argument("--width", type=float, default=None, help="Chiều rộng khu vườn (m)")
    p_plan.add_argument("--length", type=float, default=None, help="Chiều dài khu vườn (m)")
    p_plan.add_argument("--interval", type=float, default=None, help="Chu kỳ chụp thực tế RAW+JPG (giây/ảnh)")

    p_exp = sub.add_parser("check-exposure", help="Kiểm tra cháy sáng tấm trắng < 80%% trước khi chụp chính thức")
    p_exp.add_argument("target", type=Path, help="Thư mục chứa .RAW hoặc 1 file .RAW")
    p_exp.add_argument("--roi", nargs=4, type=int, metavar=("X0", "Y0", "X1", "Y1"), default=None)
    p_exp.add_argument("--csv", type=Path, default=None)

    sub.add_parser("validate", help="Kiểm tra toàn vẹn dữ liệu đầu vào (dark, tấm trắng, survey, GPS, khóa phơi sáng)")
    sub.add_parser("calibrate", help="Chuẩn hóa Phương án B toàn bộ ảnh survey -> xuất 16-bit TIFF cho OpenDroneMap")
    sub.add_parser("odm-cmd", help="In lệnh chạy Docker OpenDroneMap (không GCP và có GCP)")

    p_ndvi = sub.add_parser("ndvi", help="Tính bản đồ NDVI tương đối & danh sách sàng lọc từ Orthomosaic GeoTIFF")
    p_ndvi.add_argument("--ortho", type=Path, required=True, help="Đường dẫn tới file Orthomosaic TIFF đa kênh (R,G,NIR)")

    sub.add_parser("report", help="Xuất báo cáo Excel & Word Lab 5")
    p_all = sub.add_parser("run-all", help="Chạy trọn gói: plan -> validate -> calibrate (nếu đủ ảnh) -> ndvi (nếu có ortho) -> report")
    p_all.add_argument("--ortho", type=Path, default=None, help="Đường dẫn tới Orthomosaic TIFF sau khi ghép ODM (tùy chọn)")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = args.root.resolve()
    cfg = _load_cfg(root, args.config)
    cam = cfg["camera"]
    sp = cfg["survey_plan"]
    paths = cfg.get("paths", {})
    data_dir = paths.get("data_dir", "data")
    output_dir = paths.get("output_dir", "outputs")

    def _get_plan(h=None, w=None, l=None, iv=None):
        return planner.compute_survey_grid(
            pole_height_m=h or sp["pole_height_m"],
            area_width_m=w or sp["area_width_m"],
            area_length_m=l or sp["area_length_m"],
            target_forward_overlap=sp["target_forward_overlap"],
            target_side_overlap=sp["target_side_overlap"],
            capture_interval_s=iv or cam["raw_jpg_interval_s"],
            focal_length_mm=cam["focal_length_mm"],
            sensor_width_mm=cam["sensor_width_mm"],
            sensor_height_mm=cam["sensor_height_mm"],
            image_width_px=cam["width"],
            image_height_px=cam["height"],
        )

    if args.cmd == "plan":
        res = _get_plan(args.height, args.width, args.length, args.interval)
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "check-exposure":
        roi = tuple(args.roi) if args.roi else None
        recs = qc.check_exposure_folder(
            args.target,
            roi=roi,
            white_level=cam["effective_white_level"],
            limit_frac=cam["exposure_limit_frac"],
            sat_dn=cam["saturation_dn"],
            csv_out=args.csv,
        )
        print(f"Checked {len(recs)//3} RAW file(s):")
        for r in recs:
            print(f"  {r['file']:<28} [{r['kind']:<5}] {r['shutter']:>6} ISO{r['iso']} | {r['band']:<5} Mean={r['mean_dn']:6.1f} P99={r['p99_dn']:6.1f} >=80%={r['percent_over_80']:5.2f}% Sat={r['percent_clipped']:5.2f}% -> {r['qc']}")
        return 0

    if args.cmd == "validate":
        val = qc.validate_lab5_dataset(root, cfg)
        print(f"Lab 5 Validation: status={val['status']} | ok={val['ok']} | counts={val['counts']}")
        for iss in val["issues"]:
            print(f"  [{iss['severity']}] {iss['code']}: {iss['message']}")
        return 0 if val["ok"] else 2

    if args.cmd == "calibrate":
        cal = calibrate.calibrate_survey_images(root, cfg)
        print(f"Đã hiệu chỉnh Phương án B {cal['exported_count']} ảnh -> {root / output_dir / 'calibrated_tiff'}")
        return 0

    if args.cmd == "odm-cmd":
        print("1) Lệnh OpenDroneMap KHÔNG GCP:")
        print("  ", odm_helper.build_odm_commands(root, use_gcp=False, output_dir=output_dir))
        print(f"2) Lệnh OpenDroneMap CÓ GCP ({data_dir}/gcp/gcp_list.txt):")
        print("  ", odm_helper.build_odm_commands(root, use_gcp=True, output_dir=output_dir))
        return 0

    if args.cmd == "ndvi":
        st = ndvi_map.analyze_orthomosaic_ndvi(
            args.ortho,
            out_dir=root / output_dir / "ndvi",
            scale=float(cfg["calibration"].get("output_tiff_scale", 10000)),
            vmin=float(cfg["ndvi_display"]["vmin"]),
            vmax=float(cfg["ndvi_display"]["vmax"]),
        )
        print(json.dumps(st, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "report":
        plan_res = _get_plan()
        gcp_res = odm_helper.evaluate_gcp_accuracy(root / data_dir / "gcp" / "gcp_points.csv")
        x = report.build_lab5_excel(root, plan_res, gcp_res, data_dir=data_dir, output_dir=output_dir)
        d = report.build_lab5_docx(root, plan_res, gcp_res, data_dir=data_dir, output_dir=output_dir)
        print(f"Generated Excel: {x}\nGenerated Word:  {d}")
        return 0

    if args.cmd == "run-all":
        plan_res = _get_plan()
        val = qc.validate_lab5_dataset(root, cfg)
        print(f"[1/4] Validation: status={val['status']} | counts={val['counts']}")
        if val["ok"]:
            cal = calibrate.calibrate_survey_images(root, cfg)
            print(f"[2/4] Calibrated {cal['exported_count']} TIFFs (Phương án B)")
        else:
            print(f"[2/4] Bỏ qua bước calibrate vì chưa đủ ảnh hợp lệ trong {data_dir}/calibration/ và {data_dir}/survey/.")
        if args.ortho and args.ortho.exists():
            st = ndvi_map.analyze_orthomosaic_ndvi(args.ortho, out_dir=root / output_dir / "ndvi")
            print(f"[3/4] NDVI tương đối TB={st['ndvi_relative_mean']:+.4f} | Alerts={st['screening_alert_count']}")
        else:
            print("[3/4] Chưa có file Orthomosaic (--ortho) -> bỏ qua bước tính bản đồ NDVI.")
        gcp_res = odm_helper.evaluate_gcp_accuracy(root / data_dir / "gcp" / "gcp_points.csv")
        x = report.build_lab5_excel(root, plan_res, gcp_res, data_dir=data_dir, output_dir=output_dir)
        d = report.build_lab5_docx(root, plan_res, gcp_res, data_dir=data_dir, output_dir=output_dir)
        print(f"[4/4] Báo cáo đã xuất:\n  - {x}\n  - {d}")
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
