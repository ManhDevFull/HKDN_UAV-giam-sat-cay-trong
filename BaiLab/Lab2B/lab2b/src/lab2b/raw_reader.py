"""RAW reader for MAPIR Survey3 ``.RAW`` files (adapter design).

Decoder facts used here were verified on the Lab 2B files themselves
(see ``config/channels.yaml`` -> ``verification``):

* File size 18,000,000 bytes = 4000 x 3000 px x 12 bit, no header.
* 12-bit packing, 2 pixels in 3 bytes, LSB-first
  (equivalent to MATLAB ``fread(..., 'ubit12=>uint16')`` on little-endian):
  ``p0 = b0 | (b1 & 0x0F) << 8`` ; ``p1 = (b1 >> 4) | b2 << 4``.
* Bayer CFA RGGB: (0,0)=R, (0,1)=G, (1,0)=G, (1,1)=B.

Pixels are NOT demosaiced: each band is read from its own CFA sites only.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Dict, Protocol, Tuple

import numpy as np

log = logging.getLogger(__name__)


class RawDecoder(Protocol):
    """Interface so another decoder can be plugged in without touching the pipeline."""

    name: str
    version: str

    def decode(self, path: Path) -> np.ndarray:  # pragma: no cover - protocol
        ...


@dataclass
class Survey3Packed12Decoder:
    """Decoder for Survey3 packed 12-bit RAW (4000x3000, no header)."""

    width: int = 4000
    height: int = 3000
    name: str = "survey3_packed12_lsb_first"
    version: str = "1.0"

    @property
    def expected_bytes(self) -> int:
        return self.width * self.height * 3 // 2

    def decode(self, path: Path) -> np.ndarray:
        """Return the CFA mosaic as ``uint16`` array of shape (height, width)."""
        path = Path(path)
        size = path.stat().st_size
        if size != self.expected_bytes:
            raise ValueError(
                f"RAW_SIZE_MISMATCH: {path.name} has {size} bytes, expected {self.expected_bytes}"
            )
        b = np.fromfile(path, dtype=np.uint8).astype(np.uint16)
        b0, b1, b2 = b[0::3], b[1::3], b[2::3]
        out = np.empty(self.width * self.height, dtype=np.uint16)
        out[0::2] = b0 | ((b1 & 0x0F) << 8)
        out[1::2] = (b1 >> 4) | (b2 << 4)
        return out.reshape(self.height, self.width)


# CFA site offsets (row, col) for each sensor colour of an RGGB mosaic.
CFA_SITES: Dict[str, Tuple[Tuple[int, int], ...]] = {
    "R": ((0, 0),),
    "G": ((0, 1), (1, 0)),
    "B": ((1, 1),),
}


def cfa_pixels(mosaic: np.ndarray, sensor_colour: str, box: Tuple[int, int, int, int]) -> np.ndarray:
    """Return all raw pixel values of one sensor colour inside ``box``.

    ``box`` = (x0, y0, x1, y1) in full-resolution sensor coordinates, x1/y1 exclusive.
    """
    x0, y0, x1, y1 = box
    vals = []
    for dy, dx in CFA_SITES[sensor_colour]:
        ys = y0 + ((dy - y0) % 2)
        xs = x0 + ((dx - x0) % 2)
        vals.append(mosaic[ys:y1:2, xs:x1:2].ravel())
    return np.concatenate(vals)


def describe(mosaic: np.ndarray) -> Dict[str, object]:
    """Basic description of a decoded mosaic (for logs/QC)."""
    return {
        "shape": list(mosaic.shape),
        "dtype": str(mosaic.dtype),
        "min": int(mosaic.min()),
        "max": int(mosaic.max()),
        "mean": float(mosaic.mean()),
    }


def preview_rgb(mosaic: np.ndarray, gain: float = 1.0) -> np.ndarray:
    """Half-resolution 8-bit preview built from CFA planes (R, mean(G), B). For ROI picking only."""
    r = mosaic[0::2, 0::2].astype(np.float32)
    g = (mosaic[0::2, 1::2].astype(np.float32) + mosaic[1::2, 0::2]) / 2
    b = mosaic[1::2, 1::2].astype(np.float32)
    rgb = np.stack([r, g, b], axis=-1)
    rgb = np.clip(rgb * gain / 4095.0, 0, 1) ** (1 / 2.2)
    return (rgb * 255).astype(np.uint8)
