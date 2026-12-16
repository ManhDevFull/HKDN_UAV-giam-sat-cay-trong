"""Command-line interface for the Lab 2B processing pipeline."""
from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

from . import ingest, pipeline, report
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
    p_all.add_argument("--strict", action="store_true",
                       help="Stop right after validate if any session is incomplete")
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    proj = pipeline.Project(args.root)
    _setup_logging(proj.out / "logs")
    log = logging.getLogger("lab2b.cli")

    try:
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
            outs = [args.output] if args.output else [tpl]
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
            outs = [tpl]
            report.generate_charts(proj)
            report.populate_workbook(proj, tpl, outs)
            with open(proj.out / "logs" / "run_info.json", "w", encoding="utf-8") as f:
                json.dump(pipeline.run_info(proj), f, ensure_ascii=False, indent=2)
            print("run-all completed.")
            return 0

    except ChannelMappingUnverified as exc:
        log.error("%s", exc)
        return 3
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
