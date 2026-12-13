"""Unit tests for the Lab 2B pipeline (required by AGENT_GUIDE_LAB02B.md Section 10)."""
from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

import numpy as np
import yaml

from lab2b import dark, ingest, metrics, ndvi, normalize, raw_reader, roi
from lab2b.channel_map import ChannelMappingUnverified, load_channel_map


class TestMathAndFormulas(unittest.TestCase):
    def test_dark_subtraction(self) -> None:
        self.assertAlmostEqual(dark.subtract_dark(1000.0, 7.5), 992.5)
        self.assertIsNone(dark.subtract_dark(None, 7.5))
        self.assertIsNone(dark.subtract_dark(1000.0, None))

    def test_relative_reflectance_normal_and_no_clamp(self) -> None:
        r, qc = normalize.relative_reflectance(510.0, 10.0, 1010.0)
        self.assertIsNone(qc)
        self.assertAlmostEqual(r, 0.5)
        # Value > 1 must NOT be silently clamped
        r_hi, qc_hi = normalize.relative_reflectance(1500.0, 10.0, 1010.0)
        self.assertIsNone(qc_hi)
        self.assertGreater(r_hi, 1.0)
        # Negative value (object < dark) must NOT be silently clamped
        r_neg, qc_neg = normalize.relative_reflectance(5.0, 10.0, 1010.0)
        self.assertIsNone(qc_neg)
        self.assertLess(r_neg, 0.0)

    def test_relative_reflectance_zero_or_invalid_denominator(self) -> None:
        for white_dn in (10.0, 5.0):
            r, qc = normalize.relative_reflectance(500.0, 10.0, white_dn)
            self.assertIsNone(r)
            self.assertEqual(qc, "INVALID_WHITE_DENOMINATOR")
        r, qc = normalize.relative_reflectance(500.0, None, 1000.0)
        self.assertIsNone(r)
        self.assertEqual(qc, "MISSING_DARK")

    def test_ndvi_normal_and_zero_denominator(self) -> None:
        val, qc = ndvi.ndvi(0.8, 0.2)
        self.assertIsNone(qc)
        self.assertAlmostEqual(val, 0.6)
        val0, qc0 = ndvi.ndvi(0.0, 0.0)
        self.assertIsNone(val0)
        self.assertEqual(qc0, "ZERO_DENOMINATOR")
        val_m, qc_m = ndvi.ndvi(None, 0.2)
        self.assertIsNone(val_m)
        self.assertEqual(qc_m, "MISSING_INPUT")

    def test_metrics_deviation_and_status(self) -> None:
        pct, why = metrics.relative_range_pct([1.0, 1.05, 0.95])
        self.assertIsNone(why)
        self.assertAlmostEqual(pct, 10.0)
        # Mean == 0 -> undefined
        pct0, why0 = metrics.relative_range_pct([-1.0, 0.0, 1.0])
        self.assertIsNone(pct0)
        self.assertEqual(why0, "MEAN_ZERO_UNDEFINED")
        # Missing session -> INCOMPLETE
        pct_inc, why_inc = metrics.relative_range_pct([0.5, None, 0.52])
        self.assertIsNone(pct_inc)
        self.assertEqual(why_inc, "INCOMPLETE")
        self.assertEqual(metrics.status(pct_inc, 10.0), "INCOMPLETE")
        self.assertEqual(metrics.status(4.2, 5.0), "PASS")
        self.assertEqual(metrics.status(6.1, 5.0), "FAIL")
        self.assertEqual(metrics.status(4.2, 5.0, blocked=True), "BLOCKED")


class TestRawDecoderAndChannelMap(unittest.TestCase):
    def test_packed12_roundtrip_and_size_mismatch(self) -> None:
        dec = raw_reader.Survey3Packed12Decoder(width=4, height=2)
        # 8 pixels = 12 bytes
        p0 = np.array([100, 2000, 3947, 7], dtype=np.uint16)
        p1 = np.array([300, 4095, 3902, 0], dtype=np.uint16)
        b0 = (p0 & 0xFF).astype(np.uint8)
        b1 = (((p0 >> 8) & 0x0F) | ((p1 & 0x0F) << 4)).astype(np.uint8)
        b2 = ((p1 >> 4) & 0xFF).astype(np.uint8)
        packed = np.stack([b0, b1, b2], axis=1).ravel()
        with tempfile.TemporaryDirectory() as td:
            f = Path(td) / "tiny.RAW"
            packed.tofile(f)
            m = dec.decode(f)
            self.assertEqual(m.shape, (2, 4))
            self.assertEqual(m[0, 0], 100)
            self.assertEqual(m[0, 1], 300)
            self.assertEqual(m[1, 0], 3947)
            self.assertEqual(m[1, 1], 3902)
            # Corrupt size -> ValueError
            f.write_bytes(b"short")
            with self.assertRaises(ValueError):
                dec.decode(f)

    def test_unverified_channel_mapping_stops(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            p = Path(td) / "channels.yaml"
            p.write_text(yaml.safe_dump({"status": "UNVERIFIED", "bands": {}}), encoding="utf-8")
            with self.assertRaises(ChannelMappingUnverified):
                load_channel_map(p)


class TestValidationConditions(unittest.TestCase):
    def _base_manifest(self) -> list[dict]:
        rows = []
        for s in ("S1", "S2", "S3"):
            rows.append({
                "capture_id": f"{s}_DARK", "session_id": s, "capture_type": "DARK", "scene_no": "0",
                "raw_file": f"raw/{s}_d.RAW", "jpg_file": f"jpg/{s}_d.JPG", "used_in_analysis": "yes",
                "exif_datetime_original": "2026:11:17 09:00:00", "exif_iso": 100, "exif_exposure_time_s": 0.008,
            })
            for i in (1, 2, 3):
                rows.append({
                    "capture_id": f"{s}_SCENE{i}", "session_id": s, "capture_type": "SCENE", "scene_no": str(i),
                    "raw_file": f"raw/{s}_{i}.RAW", "jpg_file": f"jpg/{s}_{i}.JPG", "used_in_analysis": "yes",
                    "exif_datetime_original": "2026:11:17 09:00:00", "exif_iso": 100, "exif_exposure_time_s": 0.008,
                })
        return rows

    def _touch_all(self, root: Path, rows: list[dict], raw_size: int = 12) -> None:
        for r in rows:
            for k, sz in (("raw_file", raw_size), ("jpg_file", 4)):
                p = root / r[k]
                p.parent.mkdir(parents=True, exist_ok=True)
                p.write_bytes(b"\x00" * sz)

    def test_complete_and_failure_modes(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            d = Path(td)
            rows = self._base_manifest()
            self._touch_all(d, rows)
            res_ok = ingest.validate(d, rows, raw_size=12)
            self.assertTrue(res_ok.ok)

            # 1. Missing session S3
            rows_no_s3 = [r for r in rows if r["session_id"] != "S3"]
            res = ingest.validate(d, rows_no_s3, raw_size=12)
            self.assertIn("MISSING_SESSION", {i.code for i in res.issues})

            # 2. Missing dark in S2
            rows_no_dark = [r for r in rows if r["capture_id"] != "S2_DARK"]
            res = ingest.validate(d, rows_no_dark, raw_size=12)
            self.assertIn("MISSING_DARK", {i.code for i in res.issues})

            # 3. Missing scene in S1
            rows_no_sc = [r for r in rows if r["capture_id"] != "S1_SCENE3"]
            res = ingest.validate(d, rows_no_sc, raw_size=12)
            self.assertIn("SCENE_COUNT", {i.code for i in res.issues})

            # 4. Missing JPG file
            (d / "jpg/S1_1.JPG").unlink()
            res = ingest.validate(d, rows, raw_size=12)
            self.assertIn("MISSING_FILE", {i.code for i in res.issues})
            self._touch_all(d, rows)

            # 5. Inconsistent camera settings across sessions
            bad_rows = [dict(r) for r in rows]
            bad_rows[0]["exif_iso"] = 400
            res = ingest.validate(d, bad_rows, raw_size=12)
            self.assertIn("INCONSISTENT_SETTINGS", {i.code for i in res.issues})

            # 6. Path outside data_dir rejected
            with self.assertRaises(ValueError):
                ingest.resolve_in_data(d, "../outside.RAW")

    def test_clipping_count_in_roi(self) -> None:
        m = np.full((10, 10), 500, dtype=np.uint16)
        m[0, 0] = 3947  # R site at (0,0) saturated
        st = roi.roi_band_stats(m, (0, 0, 10, 10), "R", sat_min=3871)
        self.assertEqual(st["n_saturated"], 1)
        self.assertEqual(st["pixel_count"], 25)


if __name__ == "__main__":
    unittest.main()
