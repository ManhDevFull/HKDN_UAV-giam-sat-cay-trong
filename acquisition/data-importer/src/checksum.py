from __future__ import annotations

import hashlib
from pathlib import Path

CHUNK_SIZE = 1024 * 1024  # 1 MiB streaming buffer for large RAW files


def compute_sha256(file_path: Path) -> str:
    hasher = hashlib.sha256()
    with file_path.open("rb") as f:
        while chunk := f.read(CHUNK_SIZE):
            hasher.update(chunk)
    return hasher.hexdigest()


def verify_sha256(file_path: Path, expected_hash: str) -> bool:
    return compute_sha256(file_path).lower() == expected_hash.strip().lower()
