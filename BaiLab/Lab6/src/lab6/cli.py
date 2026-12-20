"""CLI 1 lệnh cho Lab 6 — Phát hiện bất thường tương đối & Kiểm chứng thực địa."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Optional

from . import detector, evaluator, report


def _load_cfg(root: Path, cfg_path: Optional[Path] = None) -> dict:
    p = cfg_path or (root / "config" / "lab6_config.json")
    with open(p, encoding="utf-8") as f:
        return json.load(f)


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="lab6", description="AgriScan Lab 6 — Phát hiện bất thường & Kiểm chứng thực địa")
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2], help="Thư mục gốc Lab6/")
    ap.add_argument("--config", type=Path, default=None, help="File cấu hình lab6_config.json")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_det = sub.add_parser("detect", help="Chạy phát hiện bất thường trên Orthomosaic và xuất danh sách cảnh báo")
    p_det.add_argument("--ortho", type=Path, default=None, help="Đường dẫn tới Orthomosaic GeoTIFF (mặc định lấy từ config)")
    p_det.add_argument("--reset-field-csv", action="store_true", help="Tạo lại mẫu data/field_verification.csv (cẩn thận nếu đã nhập thực địa)")

    sub.add_parser("evaluate", help="Tính TP/FP/FN/TN, Recall, FPR và bảng quét ngưỡng từ data/field_verification.csv")
    sub.add_parser("report", help="Xuất báo cáo Excel & Word Lab 6")

    p_all = sub.add_parser("run-all", help="Chạy trọn gói: detect -> evaluate -> report")
    p_all.add_argument("--ortho", type=Path, default=None, help="Đường dẫn tới Orthomosaic GeoTIFF (tùy chọn)")
    p_all.add_argument("--reset-field-csv", action="store_true", help="Tạo lại mẫu data/field_verification.csv")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    root = args.root.resolve()
    cfg = _load_cfg(root, args.config)
    dcfg = cfg["detection"]
    ndisp = cfg["ndvi_display"]
    paths = cfg.get("paths", {})
    data_dir = paths.get("data_dir", "data")
    output_dir = paths.get("output_dir", "outputs")

    out_alerts = root / output_dir / "alerts"
    out_tuned = root / output_dir / "alerts_tuned"
    field_csv = root / data_dir / "field_verification.csv"
    eval_json = out_alerts / "evaluation_summary.json"
    tuned_cmp_json = out_tuned / "tuned_comparison.json"

    def _run_tuned_comparison(ortho: Path, det_before: dict, ev_before: dict) -> Optional[dict]:
        z_tuned = dcfg.get("z_threshold_tuned")
        if z_tuned is None:
            return None
        z_tuned_f = float(z_tuned)
        det_after = detector.detect_anomalies(
            ortho_path=ortho,
            out_dir=out_tuned,
            field_csv_path=out_tuned / "_unused_template.csv",
            grid_rows=int(dcfg["grid_rows"]),
            grid_cols=int(dcfg["grid_cols"]),
            min_valid_pixel_ratio=float(dcfg["min_valid_pixel_ratio"]),
            z_threshold_medium=z_tuned_f,
            z_threshold_high=min(float(dcfg["z_threshold_high"]), z_tuned_f),
            non_alert_sample_size=int(dcfg["non_alert_sample_size"]),
            random_seed=int(dcfg["random_seed"]),
            vmin=float(ndisp["vmin"]),
            vmax=float(ndisp["vmax"]),
            overwrite_field_template=True,
        )
        # Xóa file template tạm trong alerts_tuned để tránh nhầm với field_verification.csv chính
        tmp_tpl = out_tuned / "_unused_template.csv"
        if tmp_tpl.exists():
            tmp_tpl.unlink()
        # Tính TP/FP/FN/TN sau tinh chỉnh trên cùng bảng kiểm tra tại hiện trường
        conf_after = {}
        for row in ev_before.get("threshold_sweep", []):
            if abs(float(row["z_threshold"]) - z_tuned_f) < 1e-6:
                conf_after = row
                break
        cmp_data = {
            "before": {
                "z_threshold": float(dcfg["z_threshold_medium"]),
                "alert_count": det_before["alert_count"],
                "total_valid_units": det_before["total_valid_units"],
                "workload_reduction_pct": det_before["estimated_workload_reduction_pct"],
                "confusion": ev_before.get("confusion", {}),
                "anomaly_map_png": det_before["anomaly_map_png"],
            },
            "after": {
                "z_threshold": z_tuned_f,
                "alert_count": det_after["alert_count"],
                "total_valid_units": det_after["total_valid_units"],
                "workload_reduction_pct": det_after["estimated_workload_reduction_pct"],
                "confusion": conf_after,
                "anomaly_map_png": det_after["anomaly_map_png"],
                "alerts_csv": det_after["alerts_csv"],
            },
            "rationale": dcfg.get("tuning_rationale", ""),
        }
        tuned_cmp_json.write_text(json.dumps(cmp_data, ensure_ascii=False, indent=2), encoding="utf-8")
        return cmp_data

    def _resolve_ortho(cli_ortho: Optional[Path]) -> Path:
        if cli_ortho:
            return cli_ortho.resolve()
        return (root / cfg["input_orthomosaic"]).resolve()

    if args.cmd == "detect":
        ortho = _resolve_ortho(args.ortho)
        det = detector.detect_anomalies(
            ortho_path=ortho,
            out_dir=out_alerts,
            field_csv_path=field_csv,
            grid_rows=int(dcfg["grid_rows"]),
            grid_cols=int(dcfg["grid_cols"]),
            min_valid_pixel_ratio=float(dcfg["min_valid_pixel_ratio"]),
            z_threshold_medium=float(dcfg["z_threshold_medium"]),
            z_threshold_high=float(dcfg["z_threshold_high"]),
            non_alert_sample_size=int(dcfg["non_alert_sample_size"]),
            random_seed=int(dcfg["random_seed"]),
            vmin=float(ndisp["vmin"]),
            vmax=float(ndisp["vmax"]),
            overwrite_field_template=bool(args.reset_field_csv),
        )
        print(f"Detected {det['alert_count']}/{det['total_valid_units']} alerts -> {det['alerts_csv']}")
        print(f"Workload reduction: {det['estimated_workload_reduction_pct']}% | Map: {det['anomaly_map_png']}")
        return 0

    if args.cmd == "evaluate":
        ev = evaluator.evaluate_field_verification(field_csv, eval_json, tune_thresholds=dcfg.get("tune_thresholds"))
        print(json.dumps(ev, ensure_ascii=False, indent=2))
        return 0

    if args.cmd == "report":
        det = json.loads((out_alerts / "detection_summary.json").read_text(encoding="utf-8"))
        ev = json.loads(eval_json.read_text(encoding="utf-8"))
        tuned_cmp = json.loads(tuned_cmp_json.read_text(encoding="utf-8")) if tuned_cmp_json.exists() else None
        x = report.build_lab6_excel(root, det, ev, output_dir=output_dir, cfg=cfg, field_csv=field_csv, tuned_cmp=tuned_cmp)
        d = report.build_lab6_docx(root, det, ev, output_dir=output_dir, cfg=cfg, tuned_cmp=tuned_cmp)
        print(f"Generated Excel: {x}\nGenerated Word:  {d}")
        return 0

    if args.cmd == "run-all":
        ortho = _resolve_ortho(args.ortho)
        det = detector.detect_anomalies(
            ortho_path=ortho,
            out_dir=out_alerts,
            field_csv_path=field_csv,
            grid_rows=int(dcfg["grid_rows"]),
            grid_cols=int(dcfg["grid_cols"]),
            min_valid_pixel_ratio=float(dcfg["min_valid_pixel_ratio"]),
            z_threshold_medium=float(dcfg["z_threshold_medium"]),
            z_threshold_high=float(dcfg["z_threshold_high"]),
            non_alert_sample_size=int(dcfg["non_alert_sample_size"]),
            random_seed=int(dcfg["random_seed"]),
            vmin=float(ndisp["vmin"]),
            vmax=float(ndisp["vmax"]),
            overwrite_field_template=bool(args.reset_field_csv),
        )
        print(f"[1/3] Phát hiện bất thường: {det['alert_count']}/{det['total_valid_units']} ô cảnh báo (giảm {det['estimated_workload_reduction_pct']}% công kiểm tra)")
        ev = evaluator.evaluate_field_verification(field_csv, eval_json, tune_thresholds=dcfg.get("tune_thresholds"))
        print(f"[2/4] Kiểm chứng thực địa: status={ev['status']} ({ev['verified_rows']}/{ev['total_rows']} điểm)")
        tuned_cmp = _run_tuned_comparison(ortho, det, ev)
        if tuned_cmp:
            a = tuned_cmp["after"]
            print(f"[3/4] Chạy lại sau tinh chỉnh ngưỡng (z <= {a['z_threshold']}): {a['alert_count']}/{a['total_valid_units']} cảnh báo (giảm {a['workload_reduction_pct']}% công)")
        x = report.build_lab6_excel(root, det, ev, output_dir=output_dir, cfg=cfg, field_csv=field_csv, tuned_cmp=tuned_cmp)
        d = report.build_lab6_docx(root, det, ev, output_dir=output_dir, cfg=cfg, tuned_cmp=tuned_cmp)
        print(f"[4/4] Báo cáo đã xuất:\n  - {x}\n  - {d}")
        return 0

    return 0


if __name__ == "__main__":
    raise SystemExit(main())
