"""Shared I/O, RAW decoding, RAW/JPG pairing, dark-frame matching, and CFA ROI helpers for Lab 4 (Group A).

Reuses verified modules already in this repository without modifying them:
- ``processing/src/agriscan/calibration/decoder.py`` (MAPIR Survey3W 12-bit packed RAW & rawpy)
- ``processing/src/processing/images.py`` (conservative RAW/JPG pairing & allowlisted EXIF reading)
- ``BaiLab/Lab2B/lab2b/src/lab2b/raw_reader.py`` (half-res CFA preview helper)

Original RAW/JPG files are strictly opened read-only and never modified.
"""
from __future__ import annotations

import csv
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

import numpy as np
from PIL import Image, ImageDraw

# ---------------------------------------------------------------------------
# Wire up existing repo packages on sys.path (read-only reuse)
# ---------------------------------------------------------------------------
REPO_ROOT = Path(__file__).resolve().parents[3]
_REUSE_PATHS = (
    REPO_ROOT / "processing" / "src",
    REPO_ROOT / "BaiLab" / "Lab2B" / "lab2b" / "src",
)
for _p in _REUSE_PATHS:
    _s = str(_p)
    if _p.exists() and _s not in sys.path:
        sys.path.insert(0, _s)

from agriscan.calibration.decoder import (  # noqa: E402
    MAPIR_DEFAULT_HEIGHT,
    MAPIR_DEFAULT_WIDTH,
    decode_raw_file,
)
from lab2b.raw_reader import preview_rgb as _lab2b_preview_rgb  # noqa: E402
from processing.images import pair_jpegs, read_jpeg_metadata  # noqa: E402

# ---------------------------------------------------------------------------
# Constants & defaults (explicitly documented, overridable via config/CLI)
# ---------------------------------------------------------------------------
RAW_EXTENSIONS = {".raw", ".dng", ".cr2", ".nef", ".arw", ".tif", ".tiff", ".npy"}
JPG_EXTENSIONS = {".jpg", ".jpeg"}

DEFAULT_CFA_PATTERN = "RGGB"
# Confirmed on MAPIR Survey3W RGN in Lab 2B (channels.yaml) and Lab 3 (survey3_raw.py)
DEFAULT_BAND_TO_CFA: dict[str, str] = {
    "red": "R",
    "green": "G",
    "nir": "B",
}

# Empirically observed sensor ceiling on Survey3W in Lab 2B / Lab 3 (diagnostic reference only)
OBSERVED_SURVEY3W_PLATEAU_DN = 3871
OBSERVED_SURVEY3W_MAX_DN = 3947

_SURVEY_TAGGED_RE = re.compile(r"^(\d{4}_\d{4}_\d{6})_(.+)$")
_ISO_DATE_RE = re.compile(r"(20\d{2})[-_](\d{2})[-_](\d{2})")
_COMPACT_DATE_RE = re.compile(r"(20\d{2})(\d{2})(\d{2})")
_SESSION_PATTERNS = (
    re.compile(r"(?:^|[_\-\s/\\])(S\d+)(?:$|[_\-\s/\\])", re.IGNORECASE),
    re.compile(r"(?:^|[_\-\s/\\])(session[_\-]?\w+)(?:$|[_\-\s/\\])", re.IGNORECASE),
    re.compile(r"(?:^|[_\-\s/\\])(sang|trua|chieu|toi|morning|noon|afternoon|am|pm)(?:$|[_\-\s/\\])", re.IGNORECASE),
)


@dataclass
class CaptureRecord:
    """Represents ONE physical capture (1 RAW+JPG pair, or 1 unpaired RAW/JPG)."""

    capture_id: str
    raw_path: Path | None
    jpg_path: Path | None
    pair_status: str  # PAIRED_EXACT | PAIRED_SURVEY3_SEQ | PAIRED_SURVEY3_TAG | MISSING_JPG | MISSING_RAW | AMBIGUOUS_JPG
    date: str | None = None
    date_source: str = "unknown"
    session: str | None = None
    session_source: str = "unknown"
    capture_datetime: str | None = None
    exif_iso: int | float | None = None
    exif_exposure_s: float | None = None
    exif_model: str | None = None
    rel_dir: str = "."
    warnings: list[str] = field(default_factory=list)


def _extract_session_from_text(text: str) -> str | None:
    for pattern in _SESSION_PATTERNS:
        m = pattern.search(text)
        if m:
            return m.group(1)
    return None


def _extract_date_from_text(text: str) -> str | None:
    m = _ISO_DATE_RE.search(text)
    if m:
        candidate = f"{m.group(1)}-{m.group(2)}-{m.group(3)}"
        try:
            datetime.strptime(candidate, "%Y-%m-%d")
            return candidate
        except ValueError:
            pass
    m2 = _COMPACT_DATE_RE.search(text)
    if m2:
        candidate = f"{m2.group(1)}-{m2.group(2)}-{m2.group(3)}"
        try:
            datetime.strptime(candidate, "%Y-%m-%d")
            return candidate
        except ValueError:
            pass
    return None


def _parse_survey3_timestamp(stem: str) -> datetime | None:
    m = _SURVEY_TAGGED_RE.match(stem)
    if not m:
        return None
    try:
        return datetime.strptime(m.group(1), "%Y_%m%d_%H%M%S")
    except ValueError:
        return None


def _pair_tagged_fallback(
    unmatched_raws: list[Path],
    unmatched_jpegs: list[Path],
    max_delta_seconds: float,
) -> tuple[dict[Path, Path], list[Path]]:
    """Conservative 1-to-1 fallback for tagged Survey3 names like
    ``2026_1117_105740_lab4_01.RAW`` + ``2026_1117_105741_lab4_01.JPG``.
    """
    candidates: dict[Path, list[Path]] = {}
    claims: dict[Path, list[Path]] = {}

    for raw in unmatched_raws:
        rm = _SURVEY_TAGGED_RE.match(raw.stem)
        if not rm:
            continue
        try:
            raw_dt = datetime.strptime(rm.group(1), "%Y_%m%d_%H%M%S")
        except ValueError:
            continue
        raw_tag = rm.group(2).lower()
        matches: list[Path] = []
        for jpg in unmatched_jpegs:
            if jpg.parent != raw.parent:
                continue
            jm = _SURVEY_TAGGED_RE.match(jpg.stem)
            if not jm:
                continue
            if jm.group(2).lower() != raw_tag:
                continue
            try:
                jpg_dt = datetime.strptime(jm.group(1), "%Y_%m%d_%H%M%S")
            except ValueError:
                continue
            delta = (jpg_dt - raw_dt).total_seconds()
            if 0 <= delta <= max_delta_seconds:
                matches.append(jpg)
        if matches:
            candidates[raw] = matches
            for j in matches:
                claims.setdefault(j, []).append(raw)

    pairs: dict[Path, Path] = {}
    for raw, matches in candidates.items():
        if len(matches) == 1 and len(claims[matches[0]]) == 1:
            pairs[raw] = matches[0]

    used = set(pairs.values())
    remaining_jpegs = [j for j in unmatched_jpegs if j not in used]
    return pairs, remaining_jpegs


def _infer_capture_metadata(
    raw_path: Path | None,
    jpg_path: Path | None,
    root_dir: Path,
) -> dict[str, Any]:
    """Extract EXIF (if JPG present) and conservatively infer date/session."""
    exif: dict[str, Any] = {}
    warnings: list[str] = []

    if jpg_path is not None and jpg_path.exists():
        try:
            exif = read_jpeg_metadata(jpg_path)
        except ValueError as exc:
            warnings.append(f"EXIF_READ_FAILED:{exc}")

    anchor_path = raw_path or jpg_path
    assert anchor_path is not None
    try:
        rel_dir = str(anchor_path.parent.relative_to(root_dir)).replace("\\", "/")
    except ValueError:
        rel_dir = "."

    capture_dt: datetime | None = None
    date_val: str | None = None
    date_source = "unknown"

    # Priority 1: EXIF DateTimeOriginal
    exif_dt_str = exif.get("datetime_original")
    if exif_dt_str:
        try:
            capture_dt = datetime.fromisoformat(str(exif_dt_str))
            date_val = capture_dt.strftime("%Y-%m-%d")
            date_source = "exif"
        except ValueError:
            pass

    # Priority 2: Filename timestamp (Survey3 YYYY_MMDD_HHMMSS or ISO date)
    if date_val is None:
        for p in (raw_path, jpg_path):
            if p is None:
                continue
            dt = _parse_survey3_timestamp(p.stem)
            if dt is not None:
                capture_dt = capture_dt or dt
                date_val = dt.strftime("%Y-%m-%d")
                date_source = "filename_survey3"
                break
            d_txt = _extract_date_from_text(p.stem)
            if d_txt is not None:
                date_val = d_txt
                date_source = "filename"
                break

    # Priority 3: Relative folder name
    if date_val is None and rel_dir != ".":
        d_dir = _extract_date_from_text(rel_dir)
        if d_dir is not None:
            date_val = d_dir
            date_source = "folder"

    # Session inference: folder name -> filename -> AM/PM from capture time -> unknown
    session_val: str | None = None
    session_source = "unknown"
    if rel_dir != ".":
        sess = _extract_session_from_text(rel_dir)
        if sess is not None:
            session_val = sess
            session_source = "folder"
    if session_val is None:
        sess = _extract_session_from_text(anchor_path.stem)
        if sess is not None:
            session_val = sess
            session_source = "filename"
    if session_val is None and capture_dt is not None:
        session_val = "AM" if capture_dt.hour < 12 else "PM"
        session_source = "time_am_pm_inferred"

    return {
        "date": date_val,
        "date_source": date_source,
        "session": session_val,
        "session_source": session_source,
        "capture_datetime": capture_dt.isoformat() if capture_dt else None,
        "exif_iso": exif.get("iso"),
        "exif_exposure_s": exif.get("exposure_seconds"),
        "exif_model": exif.get("model"),
        "rel_dir": rel_dir,
        "warnings": warnings,
    }


def discover_captures(
    raw_dir: Path,
    *,
    max_delta_seconds: float = 3.0,
) -> list[CaptureRecord]:
    """Scan ``raw_dir`` recursively and pair RAW + JPG so 1 pair = 1 capture.

    Reuses ``processing.images.pair_jpegs`` per directory, plus a conservative
    tagged-Survey3 fallback for renamed files sharing the same tag suffix.
    """
    raw_dir = Path(raw_dir)
    if not raw_dir.exists() or not raw_dir.is_dir():
        raise FileNotFoundError(f"Thư mục ảnh không tồn tại: {raw_dir}")

    # Group files by parent directory
    dir_raws: dict[Path, list[Path]] = {}
    dir_jpgs: dict[Path, list[Path]] = {}

    for path in sorted(raw_dir.rglob("*")):
        if not path.is_file():
            continue
        if any(part.startswith(".") for part in path.relative_to(raw_dir).parts):
            continue
        ext = path.suffix.lower()
        if ext in RAW_EXTENSIONS:
            dir_raws.setdefault(path.parent, []).append(path)
        elif ext in JPG_EXTENSIONS:
            dir_jpgs.setdefault(path.parent, []).append(path)

    all_dirs = sorted(set(dir_raws) | set(dir_jpgs))
    records: list[CaptureRecord] = []
    used_ids: set[str] = set()

    def _make_id(anchor: Path) -> str:
        base = anchor.stem
        if base not in used_ids:
            used_ids.add(base)
            return base
        rel = str(anchor.parent.relative_to(raw_dir)).replace("\\", "/").replace("/", "__")
        candidate = f"{rel}__{base}" if rel != "." else base
        idx = 2
        while candidate in used_ids:
            candidate = f"{base}_{idx}"
            idx += 1
        used_ids.add(candidate)
        return candidate

    for folder in all_dirs:
        raws = sorted(dir_raws.get(folder, []))
        jpgs = sorted(dir_jpgs.get(folder, []))

        pairs, unmatched_jpgs, reasons = pair_jpegs(
            raws, jpgs, max_delta_seconds=max_delta_seconds
        )

        # Conservative tagged Survey3 fallback for remaining unmatched files
        still_unmatched_raws = [
            r for r in raws if r not in pairs and reasons.get(r) == "no_matching_jpeg"
        ]
        tagged_pairs, remaining_jpgs = _pair_tagged_fallback(
            still_unmatched_raws, unmatched_jpgs, max_delta_seconds=max_delta_seconds
        )

        # Build CaptureRecord for each RAW (paired or unpaired)
        for raw in raws:
            if raw in pairs:
                jpg = pairs[raw]
                reason = reasons[raw]
                status = (
                    "PAIRED_EXACT"
                    if reason == "exact_stem"
                    else "PAIRED_SURVEY3_SEQ"
                )
            elif raw in tagged_pairs:
                jpg = tagged_pairs[raw]
                status = "PAIRED_SURVEY3_TAG"
            else:
                jpg = None
                status = (
                    "AMBIGUOUS_JPG"
                    if reasons.get(raw) == "ambiguous_jpeg_candidates"
                    else "MISSING_JPG"
                )

            meta = _infer_capture_metadata(raw, jpg, raw_dir)
            warns = list(meta["warnings"])
            if status in ("MISSING_JPG", "AMBIGUOUS_JPG"):
                warns.append(status)

            records.append(
                CaptureRecord(
                    capture_id=_make_id(raw),
                    raw_path=raw,
                    jpg_path=jpg,
                    pair_status=status,
                    date=meta["date"],
                    date_source=meta["date_source"],
                    session=meta["session"],
                    session_source=meta["session_source"],
                    capture_datetime=meta["capture_datetime"],
                    exif_iso=meta["exif_iso"],
                    exif_exposure_s=meta["exif_exposure_s"],
                    exif_model=meta["exif_model"],
                    rel_dir=meta["rel_dir"],
                    warnings=warns,
                )
            )

        # Build CaptureRecord for orphan JPGs (missing RAW — never measured quantitatively)
        for jpg in remaining_jpgs:
            meta = _infer_capture_metadata(None, jpg, raw_dir)
            warns = list(meta["warnings"]) + ["MISSING_RAW"]
            records.append(
                CaptureRecord(
                    capture_id=_make_id(jpg),
                    raw_path=None,
                    jpg_path=jpg,
                    pair_status="MISSING_RAW",
                    date=meta["date"],
                    date_source=meta["date_source"],
                    session=meta["session"],
                    session_source=meta["session_source"],
                    capture_datetime=meta["capture_datetime"],
                    exif_iso=meta["exif_iso"],
                    exif_exposure_s=meta["exif_exposure_s"],
                    exif_model=meta["exif_model"],
                    rel_dir=meta["rel_dir"],
                    warnings=warns,
                )
            )

    records.sort(key=lambda r: (r.date or "9999-99-99", r.capture_datetime or "", r.capture_id))
    return records


def load_manifest_overrides(manifest_path: Path | None) -> dict[str, dict[str, str]]:
    """Load optional per-capture overrides from CSV.

    Supported columns: ``image`` (or ``capture_id`` / ``raw_file``), ``date``,
    ``session``, ``cluster_id``, ``dark_file``, ``exclude``.
    """
    if manifest_path is None:
        return {}
    path = Path(manifest_path)
    if not path.exists():
        raise FileNotFoundError(f"Không tìm thấy file manifest: {path}")
    overrides: dict[str, dict[str, str]] = {}
    with path.open("r", encoding="utf-8-sig", newline="") as f:
        for row in csv.DictReader(f):
            key = (
                (row.get("capture_id") or "").strip()
                or (row.get("image") or "").strip()
                or (row.get("raw_file") or "").strip()
            )
            if not key:
                continue
            cleaned = {k.strip(): (v.strip() if isinstance(v, str) else "") for k, v in row.items() if k}
            overrides[key] = cleaned
            # Also index by stem in case caller wrote filename with extension
            stem = Path(key).stem
            if stem and stem not in overrides:
                overrides[stem] = cleaned
    return overrides


def apply_manifest_overrides(
    captures: list[CaptureRecord],
    overrides: dict[str, dict[str, str]],
) -> list[CaptureRecord]:
    """Apply optional manifest date/session overrides to discovered captures."""
    if not overrides:
        return captures
    result: list[CaptureRecord] = []
    for cap in captures:
        ov = overrides.get(cap.capture_id)
        if ov is None and cap.raw_path is not None:
            ov = overrides.get(cap.raw_path.name) or overrides.get(cap.raw_path.stem)
        if ov is None and cap.jpg_path is not None:
            ov = overrides.get(cap.jpg_path.name) or overrides.get(cap.jpg_path.stem)
        if ov:
            if ov.get("exclude", "").lower() in ("1", "true", "yes", "y"):
                continue
            if ov.get("date"):
                cap.date = ov["date"]
                cap.date_source = "manifest"
            if ov.get("session"):
                cap.session = ov["session"]
                cap.session_source = "manifest"
        result.append(cap)
    return result


def discover_dark_frames(
    dark_dir: Path | None,
    *,
    max_delta_seconds: float = 3.0,
) -> list[CaptureRecord]:
    """Discover dark frames in ``dark_dir`` (reusing ``discover_captures``)."""
    if dark_dir is None:
        return []
    dark_dir = Path(dark_dir)
    if not dark_dir.exists():
        return []
    return discover_captures(dark_dir, max_delta_seconds=max_delta_seconds)


def match_dark_frames(
    capture: CaptureRecord,
    dark_records: list[CaptureRecord],
    *,
    dark_dir: Path | None = None,
    explicit_dark_file: str | None = None,
    allow_shared_dark: bool = False,
) -> tuple[str, list[Path]]:
    """Match one capture to its corresponding dark RAW file(s).

    Returns ``(match_status, list_of_dark_raw_paths)``. Never fabricates values.
    """
    if explicit_dark_file:
        p = Path(explicit_dark_file)
        if not p.is_absolute() and dark_dir is not None:
            p = dark_dir / p
        if p.exists() and p.is_file():
            return "explicit", [p]
        return "MISSING_DARK_EXPLICIT", []

    valid_darks = [d for d in dark_records if d.raw_path is not None]
    if not valid_darks:
        return "MISSING_DARK", []

    # Priority 1: exact (date, session)
    if capture.date and capture.session:
        exact = [
            d.raw_path
            for d in valid_darks
            if d.date == capture.date
            and d.session is not None
            and d.session.lower() == capture.session.lower()
            and d.raw_path is not None
        ]
        if exact:
            return "matched_date_session", exact

    # Priority 2: same date
    if capture.date:
        same_date = [
            d.raw_path
            for d in valid_darks
            if d.date == capture.date and d.raw_path is not None
        ]
        if same_date:
            return "matched_date_only", same_date

    # Priority 3: only if explicitly opted in by user
    if allow_shared_dark:
        return "shared_dark_fallback", [d.raw_path for d in valid_darks if d.raw_path is not None]

    return "MISSING_DARK", []


def decode_raw_checked(
    raw_path: Path,
    *,
    width: int = MAPIR_DEFAULT_WIDTH,
    height: int = MAPIR_DEFAULT_HEIGHT,
) -> tuple[np.ndarray, dict[str, Any]]:
    """Decode RAW via ``agriscan.calibration.decoder.decode_raw_file`` and normalize bit-depth metadata."""
    mosaic, meta = decode_raw_file(raw_path, width=width, height=height)
    meta = dict(meta)

    white_level = meta.get("white_level")
    bit_depth = meta.get("bit_depth")
    if bit_depth is None and isinstance(white_level, (int, float)) and white_level > 0:
        # Derive nominal container bit depth from white_level (e.g. 4095 -> 12, 16383 -> 14, 65535 -> 16)
        inferred = int(np.ceil(np.log2(float(white_level) + 1.0)))
        meta["bit_depth"] = inferred
        meta["bit_depth_source"] = "inferred_from_decoder_white_level"
    elif bit_depth is not None:
        meta["bit_depth_source"] = f"decoder:{meta.get('decoder', 'unknown')}"
    else:
        meta["bit_depth_source"] = "unknown"

    return mosaic, meta


def _cfa_sites_from_pattern(cfa_pattern: str) -> dict[str, list[tuple[int, int]]]:
    pattern = cfa_pattern.upper().strip()
    if len(pattern) != 4 or set(pattern) - set("RGB"):
        raise ValueError(f"CFA pattern không hợp lệ (cần 4 ký tự RGB, vd RGGB): {cfa_pattern!r}")
    coords = ((0, 0), (0, 1), (1, 0), (1, 1))
    sites: dict[str, list[tuple[int, int]]] = {"R": [], "G": [], "B": []}
    for letter, (dy, dx) in zip(pattern, coords):
        sites[letter].append((dy, dx))
    return sites


def extract_roi_cfa_pixels(
    mosaic: np.ndarray,
    boxes: list[list[int]] | list[tuple[int, int, int, int]],
    *,
    cfa_pattern: str = DEFAULT_CFA_PATTERN,
    band_to_cfa: dict[str, str] | None = None,
) -> dict[str, np.ndarray]:
    """Extract raw, non-demosaiced CFA pixels inside the union of ``boxes`` (full-res [x0, y0, x1, y1]).

    Uses a boolean union mask so overlapping boxes never double-count pixels, and keeps
    both G1 and G2 sites as individual raw sensor pixels (no averaging before saturation QC).
    """
    if mosaic.ndim != 2:
        raise ValueError(f"Kỳ vọng mảng mosaic 2D, nhận được shape {mosaic.shape}")
    height, width = mosaic.shape
    if not boxes:
        raise ValueError("Danh sách ROI boxes rỗng.")

    mask = np.zeros((height, width), dtype=bool)
    for box in boxes:
        if len(box) != 4:
            raise ValueError(f"ROI box phải có đúng 4 số [x0, y0, x1, y1], nhận: {box}")
        x0, y0, x1, y1 = (int(round(v)) for v in box)
        x0, x1 = max(0, min(x0, x1)), min(width, max(x0, x1))
        y0, y1 = max(0, min(y0, y1)), min(height, max(y0, y1))
        if x1 <= x0 or y1 <= y0:
            raise ValueError(f"ROI box rỗng hoặc nằm ngoài khung ảnh ({width}x{height}): {box}")
        mask[y0:y1, x0:x1] = True

    sites = _cfa_sites_from_pattern(cfa_pattern)
    mapping = band_to_cfa or DEFAULT_BAND_TO_CFA
    out: dict[str, np.ndarray] = {}

    for band_name, cfa_letter in mapping.items():
        letter = cfa_letter.upper()
        if letter not in sites or not sites[letter]:
            raise ValueError(f"Không tìm thấy vị trí CFA {letter!r} trong pattern {cfa_pattern!r}")
        chunks = []
        for dy, dx in sites[letter]:
            sub_mask = mask[dy::2, dx::2]
            if np.any(sub_mask):
                chunks.append(mosaic[dy::2, dx::2][sub_mask])
        out[band_name] = np.concatenate(chunks) if chunks else np.array([], dtype=mosaic.dtype)

    return out


def extract_full_frame_cfa_means(
    mosaic: np.ndarray,
    *,
    cfa_pattern: str = DEFAULT_CFA_PATTERN,
    band_to_cfa: dict[str, str] | None = None,
) -> dict[str, float]:
    """Compute per-band full-frame raw CFA means (used for dark frames)."""
    sites = _cfa_sites_from_pattern(cfa_pattern)
    mapping = band_to_cfa or DEFAULT_BAND_TO_CFA
    means: dict[str, float] = {}
    for band_name, cfa_letter in mapping.items():
        vals = [
            mosaic[dy::2, dx::2].astype(np.float64)
            for dy, dx in sites[cfa_letter.upper()]
        ]
        means[band_name] = float(np.mean([v.mean() for v in vals]))
    return means


def build_raw_preview(
    mosaic: np.ndarray,
    *,
    white_level: float = 4095.0,
    percentile_hi: float = 99.5,
) -> np.ndarray:
    """Build a half-resolution 8-bit RGB preview from a raw Bayer mosaic for ROI picking only."""
    p_hi = float(np.percentile(mosaic[::4, ::4], percentile_hi))
    gain = float(np.clip(0.92 * white_level / max(p_hi, 1.0), 0.5, 20.0))
    if abs(white_level - 4095.0) < 1e-6:
        return _lab2b_preview_rgb(mosaic, gain=gain)
    r = mosaic[0::2, 0::2].astype(np.float32)
    g = (mosaic[0::2, 1::2].astype(np.float32) + mosaic[1::2, 0::2].astype(np.float32)) / 2.0
    b = mosaic[1::2, 1::2].astype(np.float32)
    rgb = np.stack([r, g, b], axis=-1)
    rgb = np.clip(rgb * gain / max(white_level, 1.0), 0.0, 1.0) ** (1.0 / 2.2)
    return (rgb * 255.0).astype(np.uint8)


def save_roi_overlay(
    preview_img: np.ndarray,
    full_shape: tuple[int, int],
    white_boxes: list[list[int]],
    units: list[dict[str, Any]],
    out_path: Path,
    title: str = "",
) -> None:
    """Save an 8-bit PNG showing drawn ROIs (in full-res coordinates scaled onto preview)."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    img = Image.fromarray(preview_img.copy())
    draw = ImageDraw.Draw(img)

    full_h, full_w = full_shape
    pv_h, pv_w = preview_img.shape[:2]
    sx = pv_w / float(full_w)
    sy = pv_h / float(full_h)

    def _draw_box(box: list[int], color: tuple[int, int, int], label: str) -> None:
        x0, y0, x1, y1 = box
        rx0, ry0 = int(round(x0 * sx)), int(round(y0 * sy))
        rx1, ry1 = int(round(x1 * sx)), int(round(y1 * sy))
        draw.rectangle([rx0, ry0, rx1, ry1], outline=color, width=3)
        draw.text((rx0 + 4, max(0, ry0 - 14)), label, fill=color)

    for idx, box in enumerate(white_boxes):
        _draw_box(box, (255, 255, 0), f"white_target[{idx}]")

    for unit in units:
        group = unit.get("group", "")
        uid = unit.get("unit_id", "unit")
        color = (255, 80, 80) if group == "ngung_tuoi" else (80, 220, 255)
        for idx, box in enumerate(unit.get("boxes", [])):
            suffix = f"#{idx}" if len(unit.get("boxes", [])) > 1 else ""
            _draw_box(box, color, f"{uid} ({group}){suffix}")

    if title:
        draw.text((8, 8), title, fill=(255, 255, 255))

    img.save(out_path)
