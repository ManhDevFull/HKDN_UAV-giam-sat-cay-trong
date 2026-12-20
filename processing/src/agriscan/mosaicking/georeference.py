"""Ground Control Point (GCP) parsing, CRS validation, and ODM gcp_list.txt export (M3.3)."""

from __future__ import annotations

import csv
import math
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from pyproj import CRS


def _parse_finite(value: str | None, field: str, row_idx: int) -> float:
    if value is None or not str(value).strip():
        raise ValueError(f"Row {row_idx}: missing required numeric field '{field}'")
    try:
        parsed = float(value)
    except ValueError as exc:
        raise ValueError(f"Row {row_idx}: invalid number for '{field}': {value!r}") from exc
    if not math.isfinite(parsed):
        raise ValueError(f"Row {row_idx}: '{field}' must be finite, got {value!r}")
    return parsed


def load_gcp_csv(gcp_csv_path: str | Path) -> dict[str, Any]:
    """Load and validate a Group A GCP CSV file (gcp_id, x, y, z, crs, ...).

    Ensures all GCPs share one valid CRS and never mix geographic degrees with projected metres.
    """
    path = Path(gcp_csv_path)
    if not path.is_file():
        raise FileNotFoundError(f"GCP file not found: {path}")

    records: list[dict[str, Any]] = []
    crs_values: set[str] = set()

    with path.open("r", encoding="utf-8-sig", newline="") as handle:
        reader = csv.DictReader(handle)
        if not reader.fieldnames:
            raise ValueError(f"GCP CSV is empty or missing header: {path}")

        required = {"gcp_id", "x", "y", "z", "crs"}
        missing = required - set(reader.fieldnames)
        if missing:
            raise ValueError(f"GCP CSV missing required columns: {sorted(missing)}")

        for row_idx, row in enumerate(reader, start=2):
            gcp_id = (row.get("gcp_id") or "").strip()
            if not gcp_id:
                raise ValueError(f"Row {row_idx}: empty 'gcp_id'")

            crs_str = (row.get("crs") or "").strip()
            if not crs_str or "XXXX" in crs_str.upper():
                raise ValueError(f"Row {row_idx}: unconfirmed or placeholder CRS {crs_str!r}")
            try:
                parsed_crs = CRS.from_user_input(crs_str)
            except Exception as exc:
                raise ValueError(f"Row {row_idx}: invalid CRS {crs_str!r}") from exc

            canonical_crs = parsed_crs.to_string()
            crs_values.add(canonical_crs)

            x = _parse_finite(row.get("x"), "x", row_idx)
            y = _parse_finite(row.get("y"), "y", row_idx)
            z = _parse_finite(row.get("z"), "z", row_idx)

            if parsed_crs.is_geographic and not (-180.0 <= x <= 180.0 and -90.0 <= y <= 90.0):
                raise ValueError(
                    f"Row {row_idx}: geographic coordinates ({x}, {y}) out of WGS84 bounds; "
                    "do not mix projected metres with EPSG:4326"
                )

            item: dict[str, Any] = {
                "gcp_id": gcp_id,
                "x": x,
                "y": y,
                "z": z,
                "crs": canonical_crs,
                "description": (row.get("description") or "").strip(),
            }

            px_raw = (row.get("pixel_x") or "").strip()
            py_raw = (row.get("pixel_y") or "").strip()
            img_name = (row.get("image_name") or "").strip()
            if px_raw or py_raw or img_name:
                if not (px_raw and py_raw and img_name):
                    raise ValueError(
                        f"Row {row_idx}: image observation requires all of pixel_x, pixel_y, image_name"
                    )
                item["pixel_x"] = _parse_finite(px_raw, "pixel_x", row_idx)
                item["pixel_y"] = _parse_finite(py_raw, "pixel_y", row_idx)
                item["image_name"] = img_name

            records.append(item)

    if not records:
        raise ValueError(f"GCP CSV contains no GCP rows: {path}")
    if len(crs_values) > 1:
        raise ValueError(f"GCP CSV mixes multiple CRS values: {sorted(crs_values)}")

    return {
        "source": str(path),
        "crs": next(iter(crs_values)),
        "count": len(records),
        "records": records,
    }


def write_odm_gcp_file(
    gcp_data: Mapping[str, Any],
    destination: str | Path,
    *,
    image_name_map: Mapping[str, str] | None = None,
) -> Path:
    """Export validated GCP image observations to OpenDroneMap gcp_list.txt format.

    Format:
        <CRS>
        <geo_x> <geo_y> <geo_z> <im_x> <im_y> <image_name> <gcp_id>
    """
    records: Sequence[Mapping[str, Any]] = gcp_data.get("records", [])
    crs = str(gcp_data.get("crs", "")).strip()
    if not crs:
        raise ValueError("GCP CRS is required to write ODM gcp_list.txt")

    lines = [crs]
    written = 0
    for rec in records:
        if "pixel_x" not in rec or "pixel_y" not in rec or "image_name" not in rec:
            continue
        img_name = str(rec["image_name"])
        if image_name_map and img_name in image_name_map:
            img_name = image_name_map[img_name]
        lines.append(
            f"{rec['x']} {rec['y']} {rec['z']} {rec['pixel_x']} {rec['pixel_y']} "
            f"{img_name} {rec['gcp_id']}"
        )
        written += 1

    if written < 3:
        raise ValueError(
            f"ODM GCP georeferencing requires at least 3 image GCP observations, found {written}"
        )

    out_path = Path(destination)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    out_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return out_path
