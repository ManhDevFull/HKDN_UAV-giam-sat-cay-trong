"""Đọc GeoTIFF tags (pixel scale, tiepoint, CRS) và chuyển tọa độ UTM (WGS84) sang kinh/vĩ độ EPSG:4326."""
from __future__ import annotations

import math
import re
from pathlib import Path
from typing import Any, Dict, Optional, Tuple

from PIL import Image


def utm_to_wgs84(easting: float, northing: float, zone: int = 49, northern: bool = True) -> Tuple[float, float]:
    """Chuyển đổi UTM WGS84 (m) sang (longitude, latitude) độ thập phân (độ chính xác < 1 mm)."""
    a = 6378137.0
    f = 1.0 / 298.257223563
    e2 = f * (2.0 - f)
    e_prime2 = e2 / (1.0 - e2)
    k0 = 0.9996

    x = easting - 500000.0
    y = northing if northern else northing - 10000000.0

    m = y / k0
    mu = m / (a * (1.0 - e2 / 4.0 - 3.0 * e2**2 / 64.0 - 5.0 * e2**3 / 256.0))
    e1 = (1.0 - math.sqrt(1.0 - e2)) / (1.0 + math.sqrt(1.0 - e2))

    j1 = 3.0 * e1 / 2.0 - 27.0 * e1**3 / 32.0
    j2 = 21.0 * e1**2 / 16.0 - 55.0 * e1**4 / 32.0
    j3 = 151.0 * e1**3 / 96.0
    j4 = 1097.0 * e1**4 / 512.0
    fp = mu + j1 * math.sin(2.0 * mu) + j2 * math.sin(4.0 * mu) + j3 * math.sin(6.0 * mu) + j4 * math.sin(8.0 * mu)

    sin_fp = math.sin(fp)
    cos_fp = math.cos(fp)
    tan_fp = math.tan(fp)

    c1 = e_prime2 * cos_fp**2
    t1 = tan_fp**2
    r1 = a * (1.0 - e2) / ((1.0 - e2 * sin_fp**2) ** 1.5)
    n1 = a / math.sqrt(1.0 - e2 * sin_fp**2)
    d = x / (n1 * k0)

    q1 = n1 * tan_fp / r1
    q2 = d**2 / 2.0
    q3 = (5.0 + 3.0 * t1 + 10.0 * c1 - 4.0 * c1**2 - 9.0 * e_prime2) * d**4 / 24.0
    q4 = (61.0 + 90.0 * t1 + 298.0 * c1 + 45.0 * t1**2 - 3.0 * c1**2 - 252.0 * e_prime2) * d**6 / 720.0
    lat = fp - q1 * (q2 - q3 + q4)

    q5 = d
    q6 = (1.0 + 2.0 * t1 + c1) * d**3 / 6.0
    q7 = (5.0 - 2.0 * c1 + 28.0 * t1 - 3.0 * c1**2 + 8.0 * e_prime2 + 24.0 * t1**2) * d**5 / 120.0
    lon0 = math.radians((zone - 1) * 6 - 180 + 3)
    lon = lon0 + (q5 - q6 + q7) / cos_fp

    return math.degrees(lon), math.degrees(lat)


def read_geotiff_meta(tiff_path: Path) -> Dict[str, Any]:
    """Đọc pixel scale, tiepoint và hệ tọa độ (UTM zone) từ header GeoTIFF."""
    with Image.open(tiff_path) as im:
        tags = im.tag_v2
        scale = tags.get(33550)   # (scale_x, scale_y, scale_z)
        tie = tags.get(33922)     # (i, j, k, x, y, z)
        crs_ascii = str(tags.get(34737, ""))
        w, h = im.size

    zone: Optional[int] = None
    northern = True
    m = re.search(r"UTM zone\s+(\d+)([NS])", crs_ascii, re.IGNORECASE)
    if m:
        zone = int(m.group(1))
        northern = m.group(2).upper() == "N"

    has_geo = bool(scale and tie and len(scale) >= 2 and len(tie) >= 5)
    return {
        "width": w,
        "height": h,
        "has_geo": has_geo,
        "crs_text": crs_ascii.strip("| "),
        "utm_zone": zone,
        "utm_northern": northern,
        "scale_x": float(scale[0]) if has_geo else None,
        "scale_y": float(scale[1]) if has_geo else None,
        "origin_x": float(tie[3]) if has_geo else None,
        "origin_y": float(tie[4]) if has_geo else None,
    }


def pixel_to_lonlat(px_x: float, px_y: float, geo_meta: Dict[str, Any]) -> Tuple[Optional[float], Optional[float]]:
    """Chuyển tọa độ pixel (px_x, px_y) trên Orthomosaic sang (longitude, latitude) WGS84."""
    if not geo_meta.get("has_geo"):
        return None, None
    world_x = geo_meta["origin_x"] + px_x * geo_meta["scale_x"]
    world_y = geo_meta["origin_y"] - px_y * geo_meta["scale_y"]
    if geo_meta.get("utm_zone") is not None:
        return utm_to_wgs84(world_x, world_y, zone=int(geo_meta["utm_zone"]), northern=bool(geo_meta["utm_northern"]))
    # Nếu GeoTIFF đã ở hệ tọa độ địa lý (độ)
    if -180.0 <= world_x <= 180.0 and -90.0 <= world_y <= 90.0:
        return world_x, world_y
    return None, None
