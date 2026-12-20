from __future__ import annotations

import argparse
import csv
import json
import shutil
import sys
from pathlib import Path

from checksum import compute_sha256, verify_sha256
from rename_images import build_stored_name
from validate_survey import (
    build_import_report,
    check_raw_jpg_pairs,
    has_calibration_file,
)

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "processing/src"))
from processing.images import pair_jpegs

RAW_EXTENSIONS = {".raw", ".cr2", ".dng", ".nef", ".arw", ".tif", ".tiff"}
JPG_EXTENSIONS = {".jpg", ".jpeg"}


def classify_image_type(path: Path) -> str | None:
    ext = path.suffix.lower()
    if ext in RAW_EXTENSIONS:
        return "RAW"
    if ext in JPG_EXTENSIONS:
        return "JPG"
    return None


def _copy_and_verify(src: Path, dst: Path) -> tuple[str, int, bool]:
    dst.parent.mkdir(parents=True, exist_ok=True)
    src_hash = compute_sha256(src)
    with src.open("rb") as source, dst.open("xb") as target:
        shutil.copyfileobj(source, target)
    shutil.copystat(src, dst)
    verified = verify_sha256(dst, src_hash)
    return src_hash, dst.stat().st_size, verified


def import_sd_card(
    *,
    source_dir: Path,
    dest_dir: Path,
    survey_id: str,
    keep_original_names: bool = False,
    calibration_before: Path | None = None,
    calibration_after: Path | None = None,
) -> dict:
    if not source_dir.exists() or not source_dir.is_dir():
        raise FileNotFoundError(f"Source directory not found: {source_dir}")

    if dest_dir.resolve().is_relative_to(source_dir.resolve()):
        raise ValueError("Destination must be outside the SD source")
    for path in (calibration_before, calibration_after):
        if path is not None and not path.is_file():
            raise FileNotFoundError(path)
    raw_dir = dest_dir / "raw"
    calib_dir = dest_dir / "calibration"
    gcp_dir = dest_dir / "gcp"
    logs_dir = dest_dir / "logs"
    for folder in (raw_dir, calib_dir, gcp_dir, logs_dir):
        if folder.is_symlink() or folder.resolve().is_relative_to(source_dir.resolve()):
            raise ValueError(f"Unsafe destination: {folder}")
        folder.mkdir(parents=True, exist_ok=True)

    for log in ("image_manifest.csv", "import-report.json"):
        if (logs_dir / log).exists():
            raise FileExistsError(f"Existing import log: {log}. Choose a new survey folder.")
    manifest_rows: list[dict[str, str | int]] = []
    all_checksums_ok = True

    candidates = sorted(p for p in source_dir.rglob("*") if p.is_file())
    pairs, _, _ = pair_jpegs([p for p in candidates if classify_image_type(p) == "RAW"],
                              [p for p in candidates if classify_image_type(p) == "JPG"])
    raw_by_jpg = {jpg: raw for raw, jpg in pairs.items()}

    # 1. Handle explicit calibration files if provided
    explicit_calib_paths: set[Path] = set()
    for target_prefix, calib_src in (
        ("target_before", calibration_before),
        ("target_after", calibration_after),
    ):
        if calib_src is not None and calib_src.exists():
            paired = pairs.get(calib_src)
            if paired:
                explicit_calib_paths.add(paired.resolve())
                name = f"{target_prefix}{paired.suffix.upper()}"
                digest, size, ok = _copy_and_verify(paired, calib_dir / name)
                all_checksums_ok = all_checksums_ok and ok
                manifest_rows.append(dict(original_name=paired.name, stored_name=f"calibration/{name}",
                                          type="JPG", size_bytes=size, sha256=digest))
            explicit_calib_paths.add(calib_src.resolve())
            stored_name = f"{target_prefix}{calib_src.suffix.upper()}"
            dst_path = calib_dir / stored_name
            sha256, size_bytes, ok = _copy_and_verify(calib_src, dst_path)
            all_checksums_ok = all_checksums_ok and ok
            manifest_rows.append(
                {
                    "original_name": calib_src.name,
                    "stored_name": f"calibration/{stored_name}",
                    "type": classify_image_type(calib_src) or "CALIBRATION",
                    "size_bytes": size_bytes,
                    "sha256": sha256,
                }
            )

    # 2. Scan source directory recursively (copy only, never modify/delete source)
    raw_stems: set[str] = set()
    jpg_stems: set[str] = set()
    stem_to_index: dict[str, int] = {}
    next_index = 1
    raw_count = 0
    jpg_count = 0

    for src_path in candidates:
        if src_path.resolve() in explicit_calib_paths:
            continue

        img_type = classify_image_type(src_path)
        if img_type is None:
            continue

        capture = raw_by_jpg.get(src_path, src_path)
        stem_lower = capture.stem.lower()
        capture_key = str(capture.relative_to(source_dir).with_suffix(""))
        # Auto-detect calibration files named target_before.* or target_after.*
        if stem_lower in {"target_before", "target_after", "dark"}:
            stored_name = f"{stem_lower}{src_path.suffix.upper()}"
            dst_path = calib_dir / stored_name
            manifest_stored = f"calibration/{stored_name}"
        else:
            if capture_key not in stem_to_index:
                stem_to_index[capture_key] = next_index
                next_index += 1
            seq_idx = stem_to_index[capture_key]
            stored_name = build_stored_name(
                src_path, seq_idx, keep_original=keep_original_names
            )
            dst_path = raw_dir / stored_name
            manifest_stored = stored_name

            if img_type == "RAW":
                raw_stems.add(capture_key)
                raw_count += 1
            else:
                jpg_stems.add(capture_key)
                jpg_count += 1

        sha256, size_bytes, ok = _copy_and_verify(src_path, dst_path)
        all_checksums_ok = all_checksums_ok and ok
        manifest_rows.append(
            {
                "original_name": src_path.name,
                "stored_name": manifest_stored,
                "type": img_type,
                "size_bytes": size_bytes,
                "sha256": sha256,
            }
        )

    seen = {}
    duplicates = []
    for row in manifest_rows:
        digest = row["sha256"]
        if digest in seen:
            duplicates.append([seen[digest], row["stored_name"]])
        seen[digest] = row["stored_name"]

    # 3. Write image_manifest.csv
    manifest_path = logs_dir / "image_manifest.csv"
    with manifest_path.open("x", newline="", encoding="utf-8") as f:
        writer = csv.DictWriter(
            f,
            fieldnames=["original_name", "stored_name", "type", "size_bytes", "sha256"],
        )
        writer.writeheader()
        writer.writerows(manifest_rows)

    # 4. Validate pairs & calibration and write import-report.json
    missing_jpg, missing_raw = check_raw_jpg_pairs(raw_stems, jpg_stems)
    calib_before_ok = has_calibration_file(calib_dir, "target_before")
    calib_after_ok = has_calibration_file(calib_dir, "target_after")

    report = build_import_report(
        survey_id=survey_id,
        raw_count=raw_count,
        jpg_count=jpg_count,
        missing_jpg=missing_jpg,
        missing_raw=missing_raw,
        calibration_before_exists=calib_before_ok,
        calibration_after_exists=calib_after_ok,
        checksum_verified=all_checksums_ok,
    )

    report["duplicates"] = duplicates
    if duplicates:
        report["import_status"] = "needs_review"
    report_path = logs_dir / "import-report.json"
    with report_path.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2, ensure_ascii=False)
    return report


def parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="AgriScan Group A - Safe SD Card Importer (Copy + SHA-256 + Manifest)"
    )
    parser.add_argument("--source", required=True, type=Path, help="Thu muc nguon tren the SD")
    parser.add_argument("--dest", required=True, type=Path, help="Thu muc survey dich (vd: AgriScan-Data/plot-A/survey_001)")
    parser.add_argument("--survey-id", required=True, help="Ma dot khao sat")
    parser.add_argument(
        "--keep-original-names",
        action="store_true",
        help="Giu nguyen ten file goc thay vi doi thanh IMG_0001.*",
    )
    parser.add_argument("--calibration-before", type=Path, default=None, help="Duong dan anh hieu chinh truoc")
    parser.add_argument("--calibration-after", type=Path, default=None, help="Duong dan anh hieu chinh sau")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv)
    report = import_sd_card(
        source_dir=args.source,
        dest_dir=args.dest,
        survey_id=args.survey_id,
        keep_original_names=args.keep_original_names,
        calibration_before=args.calibration_before,
        calibration_after=args.calibration_after,
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())
