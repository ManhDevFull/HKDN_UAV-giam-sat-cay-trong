from __future__ import annotations

from pathlib import Path
from typing import Any


def check_raw_jpg_pairs(raw_stems: set[str], jpg_stems: set[str]) -> tuple[list[str], list[str]]:
    missing_jpg = sorted(raw_stems - jpg_stems)
    missing_raw = sorted(jpg_stems - raw_stems)
    return missing_jpg, missing_raw


def has_calibration_file(calibration_dir: Path, target_prefix: str) -> bool:
    if not calibration_dir.exists():
        return False
    return any(
        p.is_file() and p.stem.lower() == target_prefix.lower()
        for p in calibration_dir.iterdir()
    )


def build_import_report(
    *,
    survey_id: str,
    raw_count: int,
    jpg_count: int,
    missing_jpg: list[str],
    missing_raw: list[str],
    calibration_before_exists: bool,
    calibration_after_exists: bool,
    checksum_verified: bool,
) -> dict[str, Any]:
    """
    Build import report. Never marks 'success' if any file, pair, calibration
    image, or checksum verification is missing or failed.
    """
    all_ok = (
        raw_count > 0
        and not missing_jpg
        and not missing_raw
        and calibration_before_exists
        and calibration_after_exists
        and checksum_verified
    )
    return {
        "survey_id": survey_id,
        "import_status": "success" if all_ok else "needs_review",
        "raw_count": raw_count,
        "jpg_count": jpg_count,
        "missing_jpg": missing_jpg,
        "missing_raw": missing_raw,
        "calibration_before_exists": calibration_before_exists,
        "calibration_after_exists": calibration_after_exists,
        "checksum_verified": checksum_verified,
    }
