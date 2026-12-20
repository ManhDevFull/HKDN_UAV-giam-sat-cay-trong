"""Unit tests cho dự án Lab 5 (chạy trên dữ liệu tổng hợp trong bộ nhớ — không cần ảnh thật)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

try:
    import tifffile
except ImportError:
    tifffile = None

from lab5 import calibrate, ndvi_map, odm_helper, planner, qc, raw_reader


def _pack_survey3_raw12(mosaic: np.ndarray) -> bytes:
    flat = mosaic.astype(np.uint16).ravel()
    p0, p1 = flat[0::2], flat[1::2]
    b0 = (p0 & 0xFF).astype(np.uint8)
    b1 = (((p0 >> 8) & 0x0F) | ((p1 & 0x0F) << 4)).astype(np.uint8)
    b2 = ((p1 >> 4) & 0xFF).astype(np.uint8)
    out = np.empty(flat.size * 3 // 2, dtype=np.uint8)
    out[0::3], out[1::3], out[2::3] = b0, b1, b2
    return out.tobytes()


class TestLab5Pipeline(unittest.TestCase):
    def test_survey_grid_planner_at_3m(self):
        g = planner.compute_survey_grid(pole_height_m=3.0, area_width_m=10.0, area_length_m=10.0)
        self.assertAlmostEqual(g["footprint_width_m"], 5.49, delta=0.1)
        self.assertAlmostEqual(g["footprint_length_m"], 4.05, delta=0.1)
        self.assertAlmostEqual(g["forward_step_m"], 0.81, delta=0.05)
        self.assertAlmostEqual(g["line_spacing_m"], 1.37, delta=0.05)
        self.assertGreater(g["total_survey_shots"], 50)

    def test_raw12_pack_unpack_roundtrip(self):
        rng = np.random.default_rng(42)
        arr = rng.integers(0, 4096, size=(8, 10), dtype=np.uint16)
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "sample.RAW"
            p.write_bytes(_pack_survey3_raw12(arr))
            decoded = raw_reader.unpack_survey3_raw12(p, height=8, width=10)
            np.testing.assert_array_equal(decoded, arr)

    def test_gps_validator_catches_zero_longitude(self):
        self.assertEqual(raw_reader.check_gps_validity(16.0779, 108.2130), "HOP_LE")
        self.assertEqual(raw_reader.check_gps_validity(16.0779, 0.0), "LOI_GPS_KINH_DO_0")
        self.assertEqual(raw_reader.check_gps_validity(None, None), "THIEU_GPS")

    def test_exposure_qc_thresholds(self):
        ok_arr = np.full((10, 10), 1500, dtype=np.float32)
        warn_arr = np.full((10, 10), 3300, dtype=np.float32)
        sat_arr = np.full((10, 10), 3947, dtype=np.float32)
        self.assertEqual(qc.analyze_band_exposure(ok_arr)["qc"], "PASS")
        self.assertEqual(qc.analyze_band_exposure(warn_arr)["qc"], "WARN_>80%")
        self.assertEqual(qc.analyze_band_exposure(sat_arr)["qc"], "FAIL_CLIPPED")

    def test_option_b_normalization_and_ndvi_screening(self):
        # Giả lập phản xạ tương đối: vùng khỏe mạnh (NIR=0.6, R=0.1 -> NDVI=0.71) và 1 ô yếu (NIR=0.2, R=0.2 -> NDVI=0.0)
        h, w = 100, 100
        stack = np.zeros((h, w, 3), dtype=np.uint16)
        stack[:, :, 0] = 1000   # Red = 0.10
        stack[:, :, 1] = 2000   # Green = 0.20
        stack[:, :, 2] = 6000   # NIR = 0.60
        # Tạo 1 ô bất thường (góc trên trái)
        stack[0:20, 0:20, 0] = 2000
        stack[0:20, 0:20, 2] = 2000
        with tempfile.TemporaryDirectory() as td:
            ortho = Path(td) / "ortho.tif"
            if tifffile is not None:
                tifffile.imwrite(ortho, stack)
            else:
                u8 = np.clip(np.round(stack.astype(np.float32) / 10000.0 * 255.0), 0, 255).astype(np.uint8)
                Image.fromarray(u8, mode="RGB").save(ortho)
            st = ndvi_map.analyze_orthomosaic_ndvi(ortho, out_dir=Path(td) / "out", grid_rows=5, grid_cols=5)
            self.assertEqual(st["signal_type"], "relative_signal")
            self.assertGreaterEqual(st["screening_alert_count"], 1)
            self.assertTrue(Path(st["ndvi_map_png"]).exists())
            self.assertTrue(Path(st["alerts_csv"]).exists())

    def test_gcp_rmse_evaluation(self):
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "gcp_points.csv"
            p.write_text(
                "gcp_id,x_or_lon,y_or_lat,z_m,crs,error_no_gcp_m,error_with_gcp_m,note\n"
                "GCP1,108.21,16.07,10,EPSG:4326,1.20,0.08,\n"
                "GCP2,108.22,16.08,10,EPSG:4326,1.60,0.10,\n",
                encoding="utf-8",
            )
            ev = odm_helper.evaluate_gcp_accuracy(p)
            self.assertEqual(ev["status"], "COMPUTED")
            self.assertGreater(ev["improvement_pct"], 90.0)


if __name__ == "__main__":
    unittest.main()
