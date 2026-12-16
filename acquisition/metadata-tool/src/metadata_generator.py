from __future__ import annotations

import json
from pathlib import Path
from typing import Any


def build_metadata(
    *,
    survey_id: str,
    plot_id: str,
    datetime_start: str,
    datetime_end: str | None = None,
    operator: str = "",
    acquisition_method: str = "pole",
    camera_model: str = "MAPIR Survey3",
    camera_filter: str = "VERIFY_ACTUAL_FILTER",
    camera_serial: str | None = None,
    height_m: float | None = None,
    gsd_cm: float | None = None,
    weather_sky: str = "",
    weather_notes: str = "",
    calibration_model: str | None = None,
    calibration_before: str | None = "calibration/target_before.RAW",
    calibration_after: str | None = "calibration/target_after.RAW",
    image_count: int = 0,
) -> dict[str, Any]:
    """
    Build a metadata dictionary conforming to Group A's schema.
    Unmeasured technical fields default to None (JSON null), never fabricated.
    """
    return {
        "survey_id": survey_id.strip(),
        "plot_id": plot_id.strip(),
        "datetime_start": datetime_start.strip(),
        "datetime_end": datetime_end.strip() if datetime_end else None,
        "operator": operator.strip(),
        "acquisition_method": acquisition_method.strip(),
        "camera": {
            "model": camera_model.strip(),
            "filter": camera_filter.strip(),
            "bands": {
                "red": None,
                "green": None,
                "nir": None,
            },
            "serial": camera_serial.strip() if camera_serial else None,
        },
        "height_m": height_m,
        "gsd_cm": gsd_cm,
        "overlap": {
            "forward": None,
            "side": None,
        },
        "weather": {
            "sky": weather_sky.strip(),
            "notes": weather_notes.strip(),
        },
        "calibration_target": {
            "model": calibration_model.strip() if calibration_model else None,
            "before": calibration_before,
            "after": calibration_after,
        },
        "image_count": image_count,
    }


def save_metadata(metadata: dict[str, Any], output_path: Path) -> Path:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_text(
        json.dumps(metadata, indent=2, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    return output_path
