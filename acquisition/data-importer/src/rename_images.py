from __future__ import annotations

from pathlib import Path


def build_stored_name(
    original_path: Path,
    sequence_index: int,
    *,
    prefix: str = "IMG",
    keep_original: bool = False,
) -> str:
    """
    Generate destination filename while preserving original extension.
    When keep_original=True, returns original filename unchanged.
    """
    if keep_original:
        return original_path.name
    ext = original_path.suffix.upper() if original_path.suffix else ""
    return f"{prefix}_{sequence_index:04d}{ext}"
