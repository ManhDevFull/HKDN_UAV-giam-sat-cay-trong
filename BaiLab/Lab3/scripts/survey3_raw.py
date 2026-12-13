"""Đọc file RAW của camera MAPIR Survey3 (bản RGN) và tách 3 kênh Red, Green, NIR.

Định dạng RAW của Survey3 (kiểm tra thực nghiệm trên bộ ảnh Lab 3):
- 4000 x 3000 điểm ảnh, 12 bit/điểm, đóng gói 2 điểm ảnh vào 3 byte
  (kiểu little-endian: px0 = b0 | (b1 & 0x0F) << 8 ; px1 = (b1 >> 4) | b2 << 4).
- Kích thước file = 4000 * 3000 * 1.5 = 18 000 000 byte.
- Mẫu Bayer RGGB: (0,0) = Red, (0,1) và (1,0) = Green, (1,1) = NIR
  (điểm ảnh "xanh lam" của cảm biến Bayer nhận NIR qua kính lọc RGN).
- Mức bão hòa thực tế của cảm biến quan sát được là 3947 DN (không phải 4095).

Để tránh nội suy (demosaic) làm lẫn kênh, mỗi kênh được lấy ở độ phân giải
một nửa (2000 x 1500): mỗi ô Bayer 2x2 cho ra 1 điểm ảnh R, G (trung bình 2 ô G), NIR.
"""
from __future__ import annotations

import numpy as np

WIDTH = 4000
HEIGHT = 3000
EXPECTED_SIZE = WIDTH * HEIGHT * 3 // 2


def read_bayer(path: str) -> np.ndarray:
    """Đọc file RAW Survey3, trả về ma trận Bayer uint16 kích thước (3000, 4000)."""
    data = np.fromfile(path, dtype=np.uint8)
    if data.size != EXPECTED_SIZE:
        raise ValueError(
            f"{path}: kích thước {data.size} byte, khác {EXPECTED_SIZE} byte của RAW Survey3 12-bit")
    b = data.reshape(-1, 3).astype(np.uint16)
    b0, b1, b2 = b[:, 0], b[:, 1], b[:, 2]
    out = np.empty(b0.size * 2, dtype=np.uint16)
    out[0::2] = b0 | ((b1 & 0x0F) << 8)
    out[1::2] = (b1 >> 4) | (b2 << 4)
    return out.reshape(HEIGHT, WIDTH)


def split_rgn(bayer: np.ndarray) -> dict[str, np.ndarray]:
    """Tách ma trận Bayer RGGB thành 3 kênh float32 ở độ phân giải 2000 x 1500.

    Trả về dict {'red', 'green', 'nir'}; ngoài ra 'green_max' là giá trị lớn hơn
    của hai ô G (dùng để phát hiện cháy sáng chính xác).
    """
    bayer = bayer.astype(np.float32)
    g1 = bayer[0::2, 1::2]
    g2 = bayer[1::2, 0::2]
    return {
        "red": bayer[0::2, 0::2],
        "green": (g1 + g2) / 2.0,
        "nir": bayer[1::2, 1::2],
        "green_max": np.maximum(g1, g2),
    }


def read_rgn(path: str) -> dict[str, np.ndarray]:
    """Đọc RAW và trả về 3 kênh Red/Green/NIR (độ phân giải 1/2)."""
    return split_rgn(read_bayer(path))
