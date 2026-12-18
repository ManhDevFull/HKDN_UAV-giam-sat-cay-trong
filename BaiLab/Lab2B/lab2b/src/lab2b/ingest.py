"""Ingest: manifest building, EXIF reading and input validation for Lab 2B.

Only files inside ``<project>/data`` are accepted. Original RAW/JPG files are opened read-only.
"""
from __future__ import annotations

import csv
import logging
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, List, Optional

import yaml
from PIL import Image, ExifTags

log = logging.getLogger(__name__)

SESSIONS = ("S1", "S2", "S3")
MANIFEST_EXIF_FIELDS = (
    "exif_datetime_original", "exif_iso", "exif_exposure_time_s", "exif_exposure_mode",
    "exif_exposure_program", "exif_model", "exif_software", "gps_lat", "gps_lon", "gps_alt_m",
)


@dataclass
class Issue:
    """One validation finding."""

    severity: str            # ERROR | WARNING
    code: str
    message: str
    session_id: Optional[str] = None
    capture_id: Optional[str] = None


@dataclass
class ValidationResult:
    issues: List[Issue] = field(default_factory=list)
    session_has_dark: Dict[str, bool] = field(default_factory=dict)
    session_scene_count: Dict[str, int] = field(default_factory=dict)

    @property
    def ok(self) -> bool:
        return not any(i.severity == "ERROR" for i in self.issues)

    def add(self, severity: str, code: str, message: str, session_id: Optional[str] = None,
            capture_id: Optional[str] = None) -> None:
        self.issues.append(Issue(severity, code, message, session_id, capture_id))
        getattr(log, "error" if severity == "ERROR" else "warning")("%s %s: %s", severity, code, message)


def resolve_in_data(data_dir: Path, rel: str) -> Path:
    """Resolve ``rel`` under ``data_dir`` and refuse anything outside it (supports merged session_*/ layout)."""
    data_dir = data_dir.resolve()
    p = (data_dir / rel).resolve()
    if data_dir not in p.parents:
        raise ValueError(f"PATH_OUTSIDE_DATA_DIR: {rel}")
    if not p.exists():
        # Tương thích ngược nếu captures_map.csv ghi raw/session_... hoặc jpg/session_... khi đã gộp thành session_...
        norm_rel = rel.replace("\\", "/")
        for prefix in ("raw/", "jpg/"):
            if norm_rel.startswith(prefix):
                alt = (data_dir / norm_rel[len(prefix):]).resolve()
                if data_dir in alt.parents and alt.exists():
                    return alt
    return p


def load_sessions(path: Path) -> dict:
    with open(path, encoding="utf-8") as f:
        return yaml.safe_load(f)


def read_csv(path: Path) -> List[dict]:
    with open(path, encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def write_csv(path: Path, rows: List[dict], fieldnames: Optional[List[str]] = None) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if fieldnames is None:
        fieldnames = list(rows[0].keys()) if rows else []
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fieldnames)
        w.writeheader()
        w.writerows(rows)


def _dms_to_deg(dms, ref) -> Optional[float]:
    try:
        d, m, s = (float(x) for x in dms)
    except Exception:
        return None
    v = d + m / 60 + s / 3600
    return -v if ref in ("S", "W") else v


def read_jpg_exif(path: Path) -> Dict[str, object]:
    """Read the EXIF fields used by Lab 2B from a camera JPG (RAW files carry no EXIF)."""
    with Image.open(path) as im:
        ex = im.getexif()
        sub = ex.get_ifd(0x8769)
        gps = {ExifTags.GPSTAGS.get(k, k): v for k, v in ex.get_ifd(0x8825).items()}
    alt = gps.get("GPSAltitude")
    return {
        "exif_datetime_original": sub.get(36867),
        "exif_iso": sub.get(34855),
        "exif_exposure_time_s": float(sub[33434]) if 33434 in sub else None,
        "exif_exposure_mode": sub.get(41986),
        "exif_exposure_program": sub.get(34850),
        "exif_model": ex.get(272),
        "exif_software": ex.get(305),
        "gps_lat": _dms_to_deg(gps.get("GPSLatitude", ()), gps.get("GPSLatitudeRef")),
        "gps_lon": _dms_to_deg(gps.get("GPSLongitude", ()), gps.get("GPSLongitudeRef")),
        "gps_alt_m": float(alt) if alt is not None else None,
    }


def build_manifest(data_dir: Path) -> List[dict]:
    """Merge the explicit RAW/JPG mapping (captures_map.csv) with EXIF read from the JPGs."""
    rows = read_csv(data_dir / "metadata" / "captures_map.csv")
    out = []
    for r in rows:
        r = dict(r)
        jpg = resolve_in_data(data_dir, r["jpg_file"])
        exif = read_jpg_exif(jpg) if jpg.exists() else {k: None for k in MANIFEST_EXIF_FIELDS}
        r.update(exif)
        out.append(r)
    write_csv(data_dir / "metadata" / "captures.csv", out)
    log.info("manifest written: %d captures", len(out))
    return out


def load_manifest(data_dir: Path) -> List[dict]:
    return read_csv(data_dir / "metadata" / "captures.csv")


def validate(data_dir: Path, manifest: List[dict], raw_size: int,
             allow_shared_dark: bool = False) -> ValidationResult:
    """Check sessions, dark/scene counts, RAW/JPG pairing, sizes and EXIF consistency."""
    res = ValidationResult()
    used = [r for r in manifest if r["used_in_analysis"] == "yes"]
    any_dark = [r for r in used if r["capture_type"] == "DARK"]
    for s in SESSIONS:
        darks = [r for r in used if r["session_id"] == s and r["capture_type"] == "DARK"]
        scenes = [r for r in used if r["session_id"] == s and r["capture_type"] == "SCENE"]
        extras = [r for r in manifest if r["session_id"] == s and r["capture_type"] == "EXTRA_SCENE"]
        res.session_has_dark[s] = len(darks) == 1 or (allow_shared_dark and len(any_dark) >= 1)
        res.session_scene_count[s] = len(scenes)
        if not darks and not scenes:
            res.add("ERROR", "MISSING_SESSION", f"session {s} has no captures", s)
        if len(darks) != 1:
            if allow_shared_dark and len(darks) == 0 and len(any_dark) >= 1:
                res.add(
                    "WARNING", "SHARED_DARK",
                    f"session {s}: using shared dark frame {any_dark[0]['capture_id']} (same ISO/shutter)",
                    s,
                )
            else:
                res.add("ERROR", "MISSING_DARK", f"session {s}: {len(darks)} dark frame(s), expected 1", s)
        if len(scenes) != 3:
            res.add("ERROR", "SCENE_COUNT", f"session {s}: {len(scenes)} scene(s), expected 3", s)
        if extras:
            res.add("WARNING", "EXTRA_SCENES",
                    f"session {s}: {len(extras)} extra scene capture(s) not used: "
                    + ", ".join(r["capture_id"] for r in extras), s)
    settings = set()
    for r in manifest:
        for key in ("raw_file", "jpg_file"):
            p = resolve_in_data(data_dir, r[key])
            if not p.exists():
                res.add("ERROR", "MISSING_FILE", f"{r['capture_id']}: {r[key]} not found",
                        r["session_id"], r["capture_id"])
            elif key == "raw_file" and p.stat().st_size != raw_size:
                res.add("ERROR", "RAW_SIZE_MISMATCH", f"{r['capture_id']}: {p.stat().st_size} bytes",
                        r["session_id"], r["capture_id"])
        if not r.get("exif_datetime_original"):
            res.add("ERROR", "MISSING_METADATA", f"{r['capture_id']}: no EXIF timestamp",
                    r["session_id"], r["capture_id"])
        settings.add((r.get("exif_iso"), r.get("exif_exposure_time_s")))
    if len(settings) > 1:
        res.add("ERROR", "INCONSISTENT_SETTINGS", f"ISO/shutter differ between captures: {sorted(settings)}")
    return res
