import json
import sys
from pathlib import Path

SRC_DIR = Path(__file__).resolve().parents[1] / "src"
sys.path.insert(0, str(SRC_DIR))

from main import main as cli_main  # noqa: E402
from metadata_generator import build_metadata, save_metadata  # noqa: E402
from validators import validate_metadata  # noqa: E402


def test_valid_metadata_passes_validation(tmp_path):
    calib_dir = tmp_path / "calibration"
    calib_dir.mkdir()
    (calib_dir / "target_before.RAW").write_bytes(b"before")
    (calib_dir / "target_after.RAW").write_bytes(b"after")

    meta = build_metadata(
        survey_id="2026-12-16_plot-A_001",
        plot_id="plot-A",
        datetime_start="2026-12-16T08:30:00+07:00",
        datetime_end="2026-12-16T09:10:00+07:00",
        operator="Nguyen Van A",
        acquisition_method="pole",
        camera_model="MAPIR Survey3",
        camera_filter="RGN",
        height_m=3.5,
        image_count=120,
    )
    errors, warnings = validate_metadata(meta, survey_dir=tmp_path)
    assert errors == []
    assert warnings == []


def test_invalid_method_and_time_order_fail():
    meta = build_metadata(
        survey_id="",
        plot_id="plot-A",
        datetime_start="2026-12-16T10:00:00+07:00",
        datetime_end="2026-12-16T09:00:00+07:00",
        acquisition_method="drone",
        height_m=-2.0,
        image_count=-1,
    )
    errors, _ = validate_metadata(meta)
    assert any("survey_id" in e for e in errors)
    assert any("datetime_start" in e for e in errors)
    assert any("acquisition_method" in e for e in errors)
    assert any("height_m" in e for e in errors)
    assert any("image_count" in e for e in errors)


def test_cli_non_interactive_creates_json(tmp_path):
    out_file = tmp_path / "metadata.json"
    code = cli_main(
        [
            "--non-interactive",
            "--survey-id",
            "2026-12-16_plot-A_002",
            "--plot-id",
            "plot-A",
            "--datetime-start",
            "2026-12-16T08:00:00+07:00",
            "--method",
            "handheld",
            "--camera-model",
            "MAPIR Survey3",
            "--camera-filter",
            "OCN",
            "--output",
            str(out_file),
        ]
    )
    assert code == 0
    assert out_file.exists()
    loaded = json.loads(out_file.read_text(encoding="utf-8"))
    assert loaded["survey_id"] == "2026-12-16_plot-A_002"
    assert loaded["camera"]["bands"]["nir"] is None


def test_exif_audit(tmp_path):
    from PIL import Image
    from exif_audit import audit
    exif = Image.Exif()
    exif[34665] = {36867: "2026:11:17 10:57:41", 33434: 0.008, 34855: 100}
    Image.new("RGB", (4, 4)).save(tmp_path / "a.JPG", exif=exif)
    row, = audit(tmp_path)
    assert row["datetime_original"] == "2026-11-17T10:57:41"
    assert row["iso"] == 100 and row["exposure_seconds"] == 0.008
    assert row["issues"] == ["missing or suspicious GPS"]
