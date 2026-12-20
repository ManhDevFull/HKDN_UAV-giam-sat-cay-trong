"""Giải mã RAW 12-bit MAPIR Survey3W (RGN), tách kênh Bayer không demosaic và đọc EXIF/GPS từ JPG kèm theo."""
from __future__ import annotations

import re
from fractions import Fraction
from pathlib import Path
from typing import Dict, List, Optional, Tuple

import numpy as np
from PIL import ExifTags, Image

RAW_EXTS = {".raw"}
JPG_EXTS = {".jpg", ".jpeg"}


def unpack_survey3_raw12(path: Path, height: int = 3000, width: int = 4000) -> np.ndarray:
    """Giải mã file .RAW 12-bit đóng gói (LSB-first, 2 pixel / 3 byte) sang ma trận uint16 (height, width)."""
    data = np.fromfile(path, dtype=np.uint8)
    expected = height * width * 3 // 2
    if data.size != expected:
        raise ValueError(f"RAW_SIZE_MISMATCH: {path.name} có {data.size} bytes, chuẩn Survey3 là {expected} bytes.")
    b = data.astype(np.uint16)
    b0, b1, b2 = b[0::3], b[1::3], b[2::3]
    out = np.empty(height * width, dtype=np.uint16)
    out[0::2] = b0 | ((b1 & 0x0F) << 8)
    out[1::2] = (b1 >> 4) | (b2 << 4)
    return out.reshape((height, width))


def split_rgn_bands(mosaic: np.ndarray) -> Dict[str, np.ndarray]:
    """Tách 3 kênh RGN (2000x1500) trực tiếp trên lưới Bayer RGGB không demosaic để tránh trộn phổ.

    - Red (660 nm):   (0, 0)
    - Green (550 nm): trung bình (0, 1) và (1, 0); giữ thêm green_max để kiểm tra bão hòa chặt
    - NIR (850 nm):   (1, 1)
    """
    red = mosaic[0::2, 0::2].astype(np.float32)
    g1 = mosaic[0::2, 1::2].astype(np.float32)
    g2 = mosaic[1::2, 0::2].astype(np.float32)
    green = 0.5 * (g1 + g2)
    green_max = np.maximum(g1, g2)
    nir = mosaic[1::2, 1::2].astype(np.float32)
    return {"red": red, "green": green, "green_max": green_max, "nir": nir}


def find_companion_jpg(raw_path: Path) -> Optional[Path]:
    """Tìm file .JPG tương ứng trong cùng thư mục (ưu tiên trùng tên, sau đó quy tắc +1 của Survey3)."""
    folder = raw_path.parent
    for ext in (".JPG", ".jpg", ".JPEG", ".jpeg"):
        cand = folder / (raw_path.stem + ext)
        if cand.exists():
            return cand
    m = re.match(r"(.+_)(\d{3})$", raw_path.stem)
    if m:
        seq = int(m.group(2))
        date_prefix = raw_path.stem[:10]
        for cand in sorted(folder.glob("*.[Jj][Pp][Gg]")):
            m2 = re.match(r"(.+_)(\d{3})$", cand.stem)
            if m2 and cand.stem.startswith(date_prefix) and int(m2.group(2)) == seq + 1:
                return cand
    return None


def _dms_to_deg(dms, ref) -> Optional[float]:
    try:
        d, m, s = (float(x) for x in dms)
    except Exception:
        return None
    val = d + m / 60.0 + s / 3600.0
    clean_ref = "".join(ch for ch in str(ref) if ord(ch) >= 32).strip()
    if clean_ref in ("S", "W"):
        val = -val
    return val


def check_gps_validity(lat: Optional[float], lon: Optional[float]) -> str:
    """Kiểm tra tọa độ GPS có hợp lệ tại khu vực Việt Nam hay bị lỗi kinh độ/vĩ độ về 0°."""
    if lat is None or lon is None:
        return "THIEU_GPS"
    if abs(lon) < 1.0:
        return "LOI_GPS_KINH_DO_0"
    if abs(lat) < 1.0:
        return "LOI_GPS_VI_DO_0"
    if not (8.0 <= lat <= 24.0 and 102.0 <= lon <= 110.0):
        return "NGOAI_VUNG_VN"
    return "HOP_LE"


def read_jpg_exif(jpg_path: Path) -> Dict[str, object]:
    """Đọc các trường EXIF & GPS cần thiết từ ảnh JPG kèm theo."""
    with Image.open(jpg_path) as im:
        exif = im.getexif() or {}
        sub = exif.get_ifd(0x8769) if hasattr(exif, "get_ifd") else {}
        gps_raw = exif.get_ifd(0x8825) if hasattr(exif, "get_ifd") else {}
    gps = {ExifTags.GPSTAGS.get(k, k): v for k, v in gps_raw.items()}

    et = sub.get(33434)
    if et is not None and float(et) > 0:
        fr = Fraction(float(et)).limit_denominator(10000)
        shutter_str = f"{fr.numerator}/{fr.denominator}" if fr.denominator != 1 else str(fr.numerator)
        shutter_s = float(et)
    else:
        shutter_str, shutter_s = "?", None

    lat = _dms_to_deg(gps.get("GPSLatitude"), gps.get("GPSLatitudeRef", ""))
    lon = _dms_to_deg(gps.get("GPSLongitude"), gps.get("GPSLongitudeRef", ""))
    alt = gps.get("GPSAltitude")
    alt_m = float(alt) if alt is not None else None

    return {
        "model": str(exif.get(272, "?")),
        "datetime": str(sub.get(36867, exif.get(306, "?"))),
        "iso": int(sub[34855]) if 34855 in sub else None,
        "shutter_str": shutter_str,
        "shutter_s": shutter_s,
        "f_number": float(sub[33437]) if 33437 in sub else None,
        "exposure_mode": int(sub[41986]) if 41986 in sub else None,
        "gps_lat": round(lat, 6) if lat is not None else None,
        "gps_lon": round(lon, 6) if lon is not None else None,
        "gps_alt_m": round(alt_m, 2) if alt_m is not None else None,
        "gps_status": check_gps_validity(lat, lon),
    }


def list_raw_jpg_pairs(folder: Path) -> List[Tuple[Path, Optional[Path]]]:
    """Liệt kê toàn bộ cặp (.RAW, .JPG tương ứng) trong một thư mục gộp chung RAW+JPG."""
    if not folder.exists():
        return []
    raws = sorted(p for p in folder.iterdir() if p.is_file() and p.suffix.lower() in RAW_EXTS)
    return [(rp, find_companion_jpg(rp)) for rp in raws]
