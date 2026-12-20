import csv
import json
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))

from import_sd import import_sd_card  # noqa: E402


def test_import_sd_complete_survey_succeeds(tmp_path):
    sd_dir = tmp_path / "sd_card"
    sd_dir.mkdir()
    (sd_dir / "DSC_0001.RAW").write_bytes(b"raw-1")
    (sd_dir / "DSC_0001.JPG").write_bytes(b"jpg-1")
    (sd_dir / "target_before.RAW").write_bytes(b"calib-before")
    (sd_dir / "target_after.RAW").write_bytes(b"calib-after")

    dest_dir = tmp_path / "survey_001"
    report = import_sd_card(
        source_dir=sd_dir,
        dest_dir=dest_dir,
        survey_id="2026-12-16_plot-A_001",
    )

    assert report["import_status"] == "success"
    assert report["raw_count"] == 1
    assert report["jpg_count"] == 1
    assert report["missing_jpg"] == []
    assert report["missing_raw"] == []
    assert report["calibration_before_exists"] is True
    assert report["calibration_after_exists"] is True
    assert report["checksum_verified"] is True

    # Source files must remain untouched
    assert (sd_dir / "DSC_0001.RAW").exists()
    assert (dest_dir / "raw" / "IMG_0001.RAW").exists()
    assert (dest_dir / "raw" / "IMG_0001.JPG").exists()
    assert (dest_dir / "calibration" / "target_before.RAW").exists()
    assert (dest_dir / "calibration" / "target_after.RAW").exists()

    manifest = dest_dir / "logs" / "image_manifest.csv"
    assert manifest.exists()
    rows = list(csv.DictReader(manifest.open(encoding="utf-8")))
    assert len(rows) == 4
    assert any(r["original_name"] == "DSC_0001.RAW" and r["stored_name"] == "IMG_0001.RAW" for r in rows)

    report_file = dest_dir / "logs" / "import-report.json"
    assert json.loads(report_file.read_text(encoding="utf-8"))["import_status"] == "success"


def test_import_sd_missing_pair_and_calibration_needs_review(tmp_path):
    sd_dir = tmp_path / "sd_card"
    sd_dir.mkdir()
    (sd_dir / "DSC_0001.RAW").write_bytes(b"raw-only")

    dest_dir = tmp_path / "survey_002"
    report = import_sd_card(
        source_dir=sd_dir,
        dest_dir=dest_dir,
        survey_id="2026-12-16_plot-A_002",
    )

    assert report["import_status"] == "needs_review"
    assert report["missing_jpg"] == ["DSC_0001"]
    assert report["calibration_before_exists"] is False
    assert report["calibration_after_exists"] is False


def test_duplicates_and_overwrite(tmp_path):
    import pytest
    sd = tmp_path / "sd"
    sd.mkdir()
    for name in ("a.RAW", "b.RAW"):
        (sd / name).write_bytes(b"duplicate")
    args = dict(source_dir=sd, dest_dir=tmp_path / "survey", survey_id="s")
    report = import_sd_card(**args)
    assert report["duplicates"] and report["import_status"] == "needs_review"
    with pytest.raises(FileExistsError):
        import_sd_card(**args)
    with pytest.raises(ValueError):
        import_sd_card(source_dir=sd, dest_dir=sd / "bad", survey_id="s")


def test_survey3_sequential_pair(tmp_path):
    from PIL import Image
    sd = tmp_path / "sd"
    sd.mkdir()
    (sd / "2026_1124_132746_013.RAW").write_bytes(b"test")
    Image.new("RGB", (4,4)).save(sd / "2026_1124_132747_014.JPG")
    report = import_sd_card(source_dir=sd, dest_dir=tmp_path / "survey", survey_id="s")
    assert not report["missing_jpg"] and not report["missing_raw"]
    assert (tmp_path / "survey/raw/IMG_0001.JPG").exists()
