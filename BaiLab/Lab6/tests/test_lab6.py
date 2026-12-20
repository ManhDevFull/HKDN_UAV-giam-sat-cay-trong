"""Unit tests cho Lab 6 (chuyển tọa độ UTM->WGS84, phát hiện bất thường và tính Recall/FPR)."""
from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
if str(SRC_DIR) not in sys.path:
    sys.path.insert(0, str(SRC_DIR))

import numpy as np
from PIL import Image

from lab6.detector import detect_anomalies
from lab6.evaluator import compute_confusion
from lab6.geo import utm_to_wgs84


class TestLab6(unittest.TestCase):
    def test_utm_to_wgs84_danang(self):
        # Tọa độ UTM 49N của Lab 5 tại Đà Nẵng (~108.213E, 16.078N)
        lon, lat = utm_to_wgs84(201824.51, 1779579.27, zone=49, northern=True)
        self.assertAlmostEqual(lon, 108.213, places=2)
        self.assertAlmostEqual(lat, 16.078, places=2)

    def test_confusion_matrix_recall_fpr(self):
        rows = [
            {"system_alert": "CO", "actual_status": "CO_VAN_DE", "cause": "thieu_nuoc", "z_score": "-2.1"},
            {"system_alert": "CO", "actual_status": "CO_VAN_DE", "cause": "sau_benh", "z_score": "-1.5"},
            {"system_alert": "CO", "actual_status": "BINH_THUONG", "cause": "bong_ram", "z_score": "-1.1"},
            {"system_alert": "KHONG", "actual_status": "BINH_THUONG", "cause": "binh_thuong", "z_score": "0.2"},
            {"system_alert": "KHONG", "actual_status": "CO_VAN_DE", "cause": "cay_non", "z_score": "-0.5"},
        ]
        c = compute_confusion(rows)
        self.assertEqual((c["TP"], c["FP"], c["FN"], c["TN"]), (2, 1, 1, 1))
        self.assertAlmostEqual(c["recall"], 2 / 3, places=4)
        self.assertAlmostEqual(c["fpr"], 0.5, places=4)

    def test_detect_anomalies_on_synthetic_ortho(self):
        with tempfile.TemporaryDirectory() as td:
            td_p = Path(td)
            # Tạo ảnh 100x100 RGB giả lập: nền khỏe mạnh (R=80, G=120, NIR=200), góc trên-trái bất thường (R=150, NIR=140)
            arr = np.zeros((100, 100, 3), dtype=np.uint8)
            arr[:, :, 0] = 80
            arr[:, :, 1] = 120
            arr[:, :, 2] = 200
            arr[0:20, 0:20, 0] = 160
            arr[0:20, 0:20, 2] = 140
            ortho = td_p / "ortho.tif"
            Image.fromarray(arr).save(ortho)
            res = detect_anomalies(
                ortho_path=ortho,
                out_dir=td_p / "alerts",
                field_csv_path=td_p / "field.csv",
                grid_rows=5,
                grid_cols=5,
                non_alert_sample_size=3,
            )
            self.assertEqual(res["total_valid_units"], 25)
            self.assertGreaterEqual(res["alert_count"], 1)
            self.assertTrue((td_p / "alerts" / "screening_alerts.csv").exists())
            self.assertTrue((td_p / "field.csv").exists())


if __name__ == "__main__":
    unittest.main()
