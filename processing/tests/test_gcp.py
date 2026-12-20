"""Unit tests for GCP parsing, CRS validation, and ODM gcp_list.txt export (M3.3)."""

from __future__ import annotations

import pytest

from agriscan.mosaicking.georeference import load_gcp_csv, write_odm_gcp_file
from agriscan.pipeline.workflow_config import load_workflow_config


def test_load_gcp_csv_and_write_odm_gcp_file(tmp_path):
    csv_path = tmp_path / "gcp_points.csv"
    csv_path.write_text(
        "gcp_id,x,y,z,crs,pixel_x,pixel_y,image_name,description\n"
        "GCP01,108.0001,13.7001,450.2,EPSG:4326,100,200,IMG_001.RAW,Corner A\n"
        "GCP02,108.0005,13.7001,450.5,EPSG:4326,1500,220,IMG_001.RAW,Corner B\n"
        "GCP03,108.0005,13.7005,451.0,EPSG:4326,1520,1200,IMG_002.RAW,Corner C\n",
        encoding="utf-8",
    )
    data = load_gcp_csv(csv_path)
    assert data["crs"] == "EPSG:4326"
    assert data["count"] == 3

    out = write_odm_gcp_file(
        data,
        tmp_path / "gcp_list.txt",
        image_name_map={"IMG_001.RAW": "frame_00001.tif", "IMG_002.RAW": "frame_00002.tif"},
    )
    lines = out.read_text(encoding="utf-8").strip().splitlines()
    assert lines[0] == "EPSG:4326"
    assert len(lines) == 4
    assert "frame_00001.tif GCP01" in lines[1]
    assert "frame_00002.tif GCP03" in lines[3]


def test_load_gcp_csv_rejects_placeholder_crs_and_mixed_crs(tmp_path):
    placeholder = tmp_path / "bad_crs.csv"
    placeholder.write_text(
        "gcp_id,x,y,z,crs\nGCP01,108.0,13.7,450.0,EPSG:XXXX\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="placeholder CRS"):
        load_gcp_csv(placeholder)

    mixed = tmp_path / "mixed_crs.csv"
    mixed.write_text(
        "gcp_id,x,y,z,crs\n"
        "GCP01,108.0,13.7,450.0,EPSG:4326\n"
        "GCP02,684000,1515000,450.0,EPSG:32648\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="mixes multiple CRS"):
        load_gcp_csv(mixed)

    out_of_bounds = tmp_path / "oob.csv"
    out_of_bounds.write_text(
        "gcp_id,x,y,z,crs\nGCP01,684000,1515000,450.0,EPSG:4326\n",
        encoding="utf-8",
    )
    with pytest.raises(ValueError, match="out of WGS84 bounds"):
        load_gcp_csv(out_of_bounds)


def test_workflow_config_validates_mosaicking_enabled(tmp_path):
    cfg = load_workflow_config()
    assert cfg["mosaicking"]["enabled"] is True

    bad = tmp_path / "bad.yaml"
    bad.write_text("mosaicking:\n  enabled: 'yes'\n", encoding="utf-8")
    with pytest.raises(ValueError, match="mosaicking.enabled"):
        load_workflow_config(bad)
