"""Band mapping: loads ``config/channels.yaml`` and refuses to run if it is not verified."""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Dict

import yaml

BANDS = ("Red", "Green", "NIR")


class ChannelMappingUnverified(RuntimeError):
    """Raised when the RAW band mapping is not verified for the camera/filter in use."""

    code = "CHANNEL_MAPPING_UNVERIFIED"


@dataclass
class ChannelMap:
    band_to_cfa: Dict[str, str]
    camera_model: str
    filter: str


def load_channel_map(path: Path, expected_model: str | None = None) -> ChannelMap:
    """Load and check the mapping. Raises :class:`ChannelMappingUnverified` if unusable."""
    with open(path, encoding="utf-8") as f:
        cfg = yaml.safe_load(f) or {}
    if cfg.get("status") != "VERIFIED":
        raise ChannelMappingUnverified(f"{ChannelMappingUnverified.code}: status={cfg.get('status')!r}")
    bands = cfg.get("bands") or {}
    missing = [b for b in BANDS if b not in bands]
    if missing:
        raise ChannelMappingUnverified(f"{ChannelMappingUnverified.code}: missing bands {missing}")
    if expected_model and cfg.get("camera_model") != expected_model:
        raise ChannelMappingUnverified(
            f"{ChannelMappingUnverified.code}: mapping is for {cfg.get('camera_model')}, data is {expected_model}"
        )
    return ChannelMap({b: bands[b]["cfa"] for b in BANDS}, cfg["camera_model"], cfg["filter"])
