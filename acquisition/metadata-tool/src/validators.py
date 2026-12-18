from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Any

ALLOWED_METHODS = {"handheld", "pole", "fixed"}


def _parse_iso_datetime(value: Any, field_name: str, errors: list[str]) -> datetime | None:
    if not isinstance(value, str) or not value.strip():
        errors.append(f"'{field_name}' must be a non-empty ISO 8601 datetime string.")
        return None
    try:
        return datetime.fromisoformat(value.strip())
    except ValueError:
        errors.append(f"'{field_name}' is not a valid ISO 8601 datetime: {value!r}")
        return None


def validate_metadata(
    data: dict[str, Any],
    survey_dir: Path | None = None,
) -> tuple[list[str], list[str]]:
    """
    Validate survey metadata against Group A rules.

    Returns (errors, warnings).
    """
    errors: list[str] = []
    warnings: list[str] = []

    if not isinstance(data.get("survey_id"), str) or not data["survey_id"].strip():
        errors.append("'survey_id' must not be empty.")

    if not isinstance(data.get("plot_id"), str) or not data["plot_id"].strip():
        errors.append("'plot_id' must not be empty.")

    dt_start = _parse_iso_datetime(data.get("datetime_start"), "datetime_start", errors)
    dt_end = None
    if data.get("datetime_end") not in (None, ""):
        dt_end = _parse_iso_datetime(data.get("datetime_end"), "datetime_end", errors)

    if dt_start and dt_end and dt_start.tzinfo != dt_end.tzinfo:
        errors.append("Inconsistent time zones")
    elif dt_start is not None and dt_end is not None and dt_start > dt_end:
        errors.append("'datetime_start' must not be after 'datetime_end'.")

    method = data.get("acquisition_method")
    if method not in ALLOWED_METHODS:
        errors.append(
            f"'acquisition_method' must be one of {sorted(ALLOWED_METHODS)}, got {method!r}."
        )

    height_m = data.get("height_m")
    if height_m is not None:
        if not isinstance(height_m, (int, float)) or isinstance(height_m, bool) or height_m <= 0:
            errors.append("'height_m' must be a positive number or null.")

    gsd_cm = data.get("gsd_cm")
    if gsd_cm is not None:
        if not isinstance(gsd_cm, (int, float)) or isinstance(gsd_cm, bool) or gsd_cm <= 0:
            errors.append("'gsd_cm' must be a positive number or null.")

    image_count = data.get("image_count")
    if not isinstance(image_count, int) or isinstance(image_count, bool) or image_count < 0:
        errors.append("'image_count' must be a non-negative integer.")

    camera = data.get("camera")
    if not isinstance(camera, dict):
        errors.append("'camera' must be an object.")
    else:
        model = camera.get("model")
        if not isinstance(model, str) or not model.strip():
            errors.append("'camera.model' must be confirmed (non-empty).")
        cam_filter = camera.get("filter")
        if not isinstance(cam_filter, str) or not cam_filter.strip():
            errors.append("'camera.filter' must be confirmed (non-empty).")
        elif cam_filter.strip() == "VERIFY_ACTUAL_FILTER":
            warnings.append("'camera.filter' is still 'VERIFY_ACTUAL_FILTER' — confirm actual filter before handoff.")

    calibration = data.get("calibration_target")
    if not isinstance(calibration, dict):
        errors.append("'calibration_target' must be an object.")
    else:
        for key in ("before", "after"):
            rel_path = calibration.get(key)
            if rel_path in (None, ""):
                warnings.append(f"calibration_target.{key} is not set (marked missing).")
            elif survey_dir is not None:
                target_file = survey_dir / str(rel_path)
                if not target_file.exists():
                    warnings.append(f"Calibration file not found on disk: {target_file}")

    return errors, warnings
