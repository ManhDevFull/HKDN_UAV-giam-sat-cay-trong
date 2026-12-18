"""Command-line interface for the Lab 2B processing pipeline."""
from __future__ import annotations

import argparse
import csv
import json
import logging
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ExifTags

from . import ingest, pipeline, raw_reader, report
from .channel_map import ChannelMappingUnverified, load_channel_map


def _setup_logging(log_dir: Path) -> None:
    log_dir.mkdir(parents=True, exist_ok=True)
    log_file = log_dir / "lab2b.log"
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=[
            logging.FileHandler(log_file, encoding="utf-8"),
            logging.StreamHandler(sys.stdout),
        ],
    )


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="lab2b", description="Lab 2B relative normalization pipeline")
    ap.add_argument("--root", type=Path, default=Path(__file__).resolve().parents[2],
                    help="Project root directory (default: lab2b/)")
    ap.add_argument("--run", dest="run_name", type=str, default=None,
                    help="Data run subfolder under data/ (e.g. Lan1, Lan2). Auto-detects Lan1 if omitted.")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_val = sub.add_parser("validate", help="Build manifest from data/ and validate dataset completeness")
    p_val.add_argument("--data-dir", type=Path, default=None)
    p_val.add_argument("--strict", action="store_true", help="Exit with non-zero code on validation errors")

    p_ins = sub.add_parser("inspect-raw", help="Decode RAW files and record dimensions/min/max/mean")
    p_ins.add_argument("--manifest", type=Path, default=None)

    p_roi = sub.add_parser("extract-roi", help="Extract per-band DN statistics for all configured ROIs")
    p_roi.add_argument("--config", type=Path, default=None)

    p_norm = sub.add_parser("normalize", help="Compute dark-subtracted relative reflectance")
    p_norm.add_argument("--config", type=Path, default=None)

    sub.add_parser("ndvi", help="Compute raw-DN NDVI (comparison) and relative NDVI")
    sub.add_parser("evaluate", help="Evaluate stability across sessions and write QC report")

    p_rep = sub.add_parser("report", help="Generate charts and populate a copy of the Excel template")
    p_rep.add_argument("--template", type=Path, default=None)
    p_rep.add_argument("--output", type=Path, default=None)

    p_all = sub.add_parser("run-all", help="Run full pipeline (stops if channel mapping is unverified)")
    p_all.add_argument("--template", type=Path, default=None)
    p_all.add_argument("--output", type=Path, default=None)
    p_all.add_argument("--strict", action="store_true",
                       help="Stop right after validate if any session is incomplete")

    p_exp = sub.add_parser(
        "check-exposure",
        help="Pre-capture exposure QC for shutter-speed testing (white panel < 80%% max DN)",
    )
    p_exp.add_argument("target", type=Path, help="Folder containing .RAW files or a single .RAW file")
    p_exp.add_argument(
        "--roi",
        nargs=4,
        type=int,
        metavar=("X0", "Y0", "X1", "Y1"),
        default=None,
        help="White-panel ROI in full 4000x3000 sensor coordinates (omit to check full frame)",
    )
    p_exp.add_argument(
        "--white-level",
        type=int,
        default=3947,
        help="Effective sensor saturation ceiling (default: 3947 DN for Survey3W; use 4095 for 12-bit theoretical max)",
    )
    p_exp.add_argument(
        "--limit-frac",
        type=float,
        default=0.80,
        help="Safe exposure control threshold fraction (default: 0.80)",
    )
    p_exp.add_argument(
        "--csv",
        type=Path,
        default=None,
        help="Optional CSV path to save shutter-test comparison table",
    )
    return ap


def _find_companion_jpg(raw_path: Path) -> Path | None:
    """Find companion .JPG in same folder or sibling jpg/<session>/ folder (supports Survey3 +1 sequence)."""
    search_dirs = [raw_path.parent]
    # e.g. data/Lan2/raw/session_morning/xxx.RAW -> data/Lan2/jpg/session_morning/
    if raw_path.parent.parent.name.lower() == "raw":
        sib = raw_path.parent.parent.parent / "jpg" / raw_path.parent.name
        if sib.exists():
            search_dirs.append(sib)
    # 1. Exact stem match
    for d in search_dirs:
        for ext in (".JPG", ".jpg", ".JPEG", ".jpeg"):
            cand = d / (raw_path.stem + ext)
            if cand.exists():
                return cand
    # 2. Survey3 +1 sequence match
    m = re.match(r"(.+_)(\d{3})$", raw_path.stem)
    if m:
        seq = int(m.group(2))
        date_prefix = raw_path.stem[:10]
        for d in search_dirs:
            for cand in sorted(d.glob("*.[Jj][Pp][Gg]")):
                m2 = re.match(r"(.+_)(\d{3})$", cand.stem)
                if m2 and cand.stem.startswith(date_prefix) and int(m2.group(2)) == seq + 1:
                    return cand
    return None


def _read_companion_exif(raw_path: Path) -> tuple[str, str]:
    """Read Shutter & ISO from companion .JPG if present."""
    jpg = _find_companion_jpg(raw_path)
    if jpg is not None:
        try:
            with Image.open(jpg) as im:
                exif = im.getexif() or {}
                tags = {ExifTags.TAGS.get(k, k): v for k, v in exif.items()}
                if hasattr(exif, "get_ifd"):
                    sub_ifd = exif.get_ifd(0x8769) or {}
                    for k, v in sub_ifd.items():
                        tags[ExifTags.TAGS.get(k, k)] = v
                et = tags.get("ExposureTime")
                if et is not None:
                    et_f = float(et)
                    shutter = f"1/{round(1.0 / et_f)}" if 0 < et_f < 1 else f"{et_f:.4g}s"
                else:
                    shutter = "?"
                iso = str(tags.get("ISOSpeedRatings", tags.get("PhotographicSensitivity", "?")))
                return shutter, iso
        except Exception:
            return "?", "?"
    return "?", "?"


def _run_check_exposure(
    target: Path,
    roi: tuple[int, int, int, int] | None,
    white_level: int,
    limit_frac: float,
    csv_out: Path | None,
) -> int:
    decoder = raw_reader.Survey3Packed12Decoder()
    raw_files = [target] if target.is_file() else sorted(target.rglob("*.RAW"))
    if not raw_files:
        print(f"No .RAW files found in {target}")
        return 1

    limit_dn = white_level * limit_frac
    box = roi if roi is not None else (0, 0, decoder.width, decoder.height)
    band_map = [("Red", "R"), ("Green", "G"), ("NIR", "B")]

    print(
        f"Exposure QC | files={len(raw_files)} | ROI={box} | "
        f"white_level={white_level} DN | limit({limit_frac*100:.0f}%)={limit_dn:.1f} DN"
    )
    print(
        f"{'File':<32} {'Shutter':>8} {'ISO':>5} {'Band':<6} "
        f"{'Mean':>7} {'P99':>7} {'Max':>6} {'>=80%':>8} {'Clipped':>8}  QC"
    )
    print("-" * 106)

    records: list[dict[str, object]] = []
    for rpath in raw_files:
        mosaic = decoder.decode(rpath)
        shutter, iso = _read_companion_exif(rpath)
        for band_name, cfa_col in band_map:
            px = raw_reader.cfa_pixels(mosaic, cfa_col, box)
            mean_dn = float(px.mean())
            p99_dn = float(np.percentile(px, 99))
            max_dn = int(px.max())
            pct_over = float((px >= limit_dn).mean() * 100.0)
            pct_clip = float((px >= white_level).mean() * 100.0)
            if pct_clip > 0.0:
                qc = "FAIL_CLIPPED"
            elif pct_over > 0.0:
                qc = "WARN_>80%"
            else:
                qc = "PASS"
            print(
                f"{rpath.name:<32} {shutter:>8} {iso:>5} {band_name:<6} "
                f"{mean_dn:>7.1f} {p99_dn:>7.1f} {max_dn:>6d} {pct_over:>7.2f}% {pct_clip:>7.2f}%  {qc}"
            )
            records.append({
                "file": rpath.name,
                "shutter": shutter,
                "iso": iso,
                "band": band_name,
                "mean_dn": round(mean_dn, 2),
                "p99_dn": round(p99_dn, 2),
                "max_dn": max_dn,
                "percent_over_80": round(pct_over, 4),
                "percent_clipped": round(pct_clip, 4),
                "qc": qc,
            })

    if csv_out is not None:
        csv_out.parent.mkdir(parents=True, exist_ok=True)
        with open(csv_out, "w", newline="", encoding="utf-8-sig") as f:
            writer = csv.DictWriter(f, fieldnames=list(records[0].keys()))
            writer.writeheader()
            writer.writerows(records)
        print(f"Saved exposure QC table -> {csv_out}")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    proj = pipeline.Project(args.root, run_name=args.run_name)
    _setup_logging(proj.out / "logs")
    log = logging.getLogger("lab2b.cli")

    try:
        if args.cmd == "check-exposure":
            roi_tuple = tuple(args.roi) if args.roi else None
            return _run_check_exposure(
                target=args.target,
                roi=roi_tuple,
                white_level=args.white_level,
                limit_frac=args.limit_frac,
                csv_out=args.csv,
            )

        if args.cmd == "validate":
            res = pipeline.step_validate(proj)
            print(f"Validation ok={res.ok}; dark={res.session_has_dark}; scenes={res.session_scene_count}")
            return 0 if (res.ok or not args.strict) else 2

        if args.cmd == "inspect-raw":
            if not (proj.data / "metadata" / "captures.csv").exists():
                ingest.build_manifest(proj.data)
            rows = pipeline.step_inspect_raw(proj)
            print(f"Inspected {len(rows)} RAW files -> {proj.qc / 'raw_inspection.csv'}")
            return 0

        if args.cmd == "extract-roi":
            cmap = load_channel_map(proj.cfg / "channels.yaml")
            rows = pipeline.step_extract_roi(proj, cmap)
            print(f"Extracted {len(rows)} ROI/band rows -> {proj.tables / 'roi_dn.csv'}")
            return 0

        if args.cmd == "normalize":
            load_channel_map(proj.cfg / "channels.yaml")
            rows = pipeline.step_normalize(proj)
            print(f"Normalized {len(rows)} rows -> {proj.tables / 'normalized_reflectance.csv'}")
            return 0

        if args.cmd == "ndvi":
            load_channel_map(proj.cfg / "channels.yaml")
            rows = pipeline.step_ndvi(proj)
            print(f"Computed {len(rows)} NDVI rows -> {proj.tables / 'ndvi.csv'}")
            return 0

        if args.cmd == "evaluate":
            load_channel_map(proj.cfg / "channels.yaml")
            rows = pipeline.step_evaluate(proj)
            print(f"Evaluated {len(rows)} metric rows -> {proj.tables / 'session_metrics.csv'}")
            return 0

        if args.cmd == "report":
            load_channel_map(proj.cfg / "channels.yaml")
            tpl = args.template or (proj.root.parent / "Lab02B_Template.xlsx")
            default_out = (
                proj.root.parent / f"Lab02B_{proj.run_name}_Bao_cao.xlsx"
                if (proj.run_name and proj.run_name != "Lan1")
                else tpl
            )
            outs = [args.output] if args.output else [default_out]
            charts = report.generate_charts(proj)
            books = report.populate_workbook(proj, tpl, outs)
            print(f"Generated {len(charts)} charts and {len(books)} workbook(s).")
            return 0

        if args.cmd == "run-all":
            res = pipeline.step_validate(proj)
            cmap = load_channel_map(proj.cfg / "channels.yaml")
            if not res.ok and args.strict:
                log.error("Stopping run-all because validation failed (--strict).")
                return 2
            pipeline.step_inspect_raw(proj)
            pipeline.step_extract_roi(proj, cmap)
            pipeline.step_normalize(proj)
            pipeline.step_ndvi(proj)
            val_dict = {
                "ok": res.ok,
                "session_has_dark": res.session_has_dark,
                "session_scene_count": res.session_scene_count,
                "issues": [i.__dict__ for i in res.issues],
            }
            pipeline.step_evaluate(proj, validation=val_dict)
            tpl = args.template or (proj.root.parent / "Lab02B_Template.xlsx")
            default_out = (
                proj.root.parent / f"Lab02B_{proj.run_name}_Bao_cao.xlsx"
                if (proj.run_name and proj.run_name != "Lan1")
                else tpl
            )
            outs = [args.output] if args.output else [default_out]
            report.generate_charts(proj)
            report.populate_workbook(proj, tpl, outs)
            with open(proj.out / "logs" / "run_info.json", "w", encoding="utf-8") as f:
                json.dump(pipeline.run_info(proj), f, ensure_ascii=False, indent=2)
            print(f"run-all completed -> {outs[0]}")
            return 0

    except ChannelMappingUnverified as exc:
        log.error("%s", exc)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
