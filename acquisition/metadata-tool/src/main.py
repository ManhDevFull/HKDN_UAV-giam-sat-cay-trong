from __future__ import annotations

import argparse
import sys
from exif_audit import audit
from pathlib import Path

from metadata_generator import build_metadata, save_metadata
from validators import ALLOWED_METHODS, validate_metadata


def _prompt(label: str, default: str | None = None, required: bool = False) -> str:
    suffix = f" [{default}]" if default is not None and default != "" else ""
    while True:
        value = input(f"{label}{suffix}: ").strip()
        if not value and default is not None:
            value = default
        if required and not value:
            print("  -> Truong nay bat buoc nhap.")
            continue
        return value


def _prompt_optional_float(label: str) -> float | None:
    while True:
        raw = input(f"{label} (bo trong neu chua do -> null): ").strip()
        if not raw:
            return None
        try:
            val = float(raw)
            if val <= 0:
                print("  -> Phai la so duong.")
                continue
            return val
        except ValueError:
            print("  -> Gia tri khong hop le, hay nhap so hoac de trong.")


def _prompt_non_negative_int(label: str, default: int = 0) -> int:
    while True:
        raw = input(f"{label} [{default}]: ").strip()
        if not raw:
            return default
        try:
            val = int(raw)
            if val < 0:
                print("  -> Phai la so nguyen >= 0.")
                continue
            return val
        except ValueError:
            print("  -> Gia tri khong hop le.")


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="AgriScan Group A - Survey Metadata Generator & Validator"
    )
    parser.add_argument("--survey-id", help="Ma dot khao sat (vd: 2026-12-16_plot-A_001)")
    parser.add_argument("--plot-id", help="Ma vung trong (vd: plot-A)")
    parser.add_argument("--datetime-start", help="Thoi gian bat dau ISO 8601")
    parser.add_argument("--datetime-end", help="Thoi gian ket thuc ISO 8601")
    parser.add_argument("--operator", default="", help="Nguoi thuc hien")
    parser.add_argument(
        "--method",
        choices=sorted(ALLOWED_METHODS),
        default=None,
        help="Phuong phap thu thap (handheld, pole, fixed)",
    )
    parser.add_argument("--camera-model", default=None, help="Model camera thuc te")
    parser.add_argument("--camera-filter", default=None, help="Filter camera thuc te")
    parser.add_argument("--camera-serial", default=None, help="Serial camera (neu co)")
    parser.add_argument("--height-m", type=float, default=None, help="Do cao chup (m)")
    parser.add_argument("--weather-sky", default="", help="Tinh trang bau troi (vd: clear, cloudy)")
    parser.add_argument("--weather-notes", default="", help="Ghi chu thoi tiet")
    parser.add_argument("--dark", help="Relative dark RAW path")
    parser.add_argument("--white-roi", nargs=4, type=int, metavar=("X","Y","W","H"))
    parser.add_argument("--image-count", type=int, default=0, help="Tong so anh da chup")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("metadata.json"),
        help="Duong dan file metadata.json dau ra",
    )
    parser.add_argument(
        "--non-interactive",
        action="store_true",
        help="Chay khong hoi tuong tac (dung tham so CLI)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)

    if args.non_interactive:
        metadata = build_metadata(
            survey_id=args.survey_id or "",
            plot_id=args.plot_id or "",
            datetime_start=args.datetime_start or "",
            datetime_end=args.datetime_end,
            operator=args.operator,
            acquisition_method=args.method or "",
            camera_model=args.camera_model or "",
            camera_filter=args.camera_filter or "VERIFY_ACTUAL_FILTER",
            camera_serial=args.camera_serial,
            height_m=args.height_m,
            weather_sky=args.weather_sky,
            weather_notes=args.weather_notes,
            image_count=args.image_count,
        )
    else:
        print("=== AgriScan Metadata Tool (Nhom A) ===")
        survey_id = args.survey_id or _prompt("Survey ID (vd: 2026-12-16_plot-A_001)", required=True)
        plot_id = args.plot_id or _prompt("Plot ID (vd: plot-A)", required=True)
        datetime_start = args.datetime_start or _prompt("Thoi gian bat dau (ISO 8601)", required=True)
        datetime_end = args.datetime_end or _prompt("Thoi gian ket thuc (ISO 8601, bo trong neu chua xong)", default="")
        operator = args.operator or _prompt("Nguoi thuc hien", default="")
        method = args.method or _prompt(f"Phuong phap ({'/'.join(sorted(ALLOWED_METHODS))})", required=True)
        camera_model = args.camera_model or _prompt("Model camera", required=True)
        camera_filter = args.camera_filter or _prompt("Filter camera thuc te", default="VERIFY_ACTUAL_FILTER", required=True)
        height_m = args.height_m if args.height_m is not None else _prompt_optional_float("Do cao chup (m)")
        weather_sky = args.weather_sky or _prompt("Thoi tiet / bau troi (vd: clear, partly_cloudy)", default="")
        weather_notes = args.weather_notes or _prompt("Ghi chu thoi tiet", default="")
        image_count = args.image_count or _prompt_non_negative_int("So luong anh", default=0)

        metadata = build_metadata(
            survey_id=survey_id,
            plot_id=plot_id,
            datetime_start=datetime_start,
            datetime_end=datetime_end or None,
            operator=operator,
            acquisition_method=method,
            camera_model=camera_model,
            camera_filter=camera_filter,
            camera_serial=args.camera_serial,
            height_m=height_m,
            weather_sky=weather_sky,
            weather_notes=weather_notes,
            image_count=image_count,
        )

    output_path: Path = args.output
    survey_dir = output_path.parent if output_path.parent != Path("") else Path(".")
    if args.dark or args.white_roi:
        target = metadata["calibration_target"]
        target.update(dark=args.dark, white_roi=args.white_roi)
        if not (survey_dir / target["after"]).is_file():
            target["after"] = None
    errors, warnings = validate_metadata(metadata, survey_dir=survey_dir)

    rows = audit(survey_dir / "raw")
    if not rows:
        warnings.append("No JPG EXIF found in raw/")
    else:
        metadata["image_exif"] = rows
        if len(rows) != metadata["image_count"]:
            warnings.append("JPG count differs from image_count")
        for key in ("iso", "exposure_seconds", "model"):
            if len({row[key] for row in rows if key in row}) > 1:
                warnings.append(f"EXIF {key} changes during survey")
        for row in rows:
            model = row.get("model") or ""
            if model in ("Survey3W_RGN", "Survey3W_OCN") and model.split("_")[-1] != metadata["camera"]["filter"]:
                errors.append(f"{row['file']}: camera filter mismatch")
            warnings.extend(f"{row['file']}: {issue}" for issue in row["issues"])
    if warnings:
        print("\n[CANH BAO]")
        for w in warnings:
            print(f"  - {w}")

    if errors:
        print("\n[LOI VALIDATION]")
        for e in errors:
            print(f"  - {e}")
        return 1

    saved = save_metadata(metadata, output_path)
    print(f"\n[OK] Da tao metadata hop le tai: {saved.resolve()}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
