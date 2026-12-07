"""Unit tests for GNDVI, SAVI (M4.2), and NDVI preview colorbar legend (M4.6)."""

from __future__ import annotations

import numpy as np
import pytest
import rasterio
from PIL import Image

from agriscan.indices.gndvi import GNDVI_NODATA, calculate_gndvi
from agriscan.indices.ndvi import calculate_ndvi
from agriscan.indices.savi import SAVI_NODATA, calculate_savi
from agriscan.indices.statistics import analyze_mosaic
from agriscan.pipeline.demo import create_demo_mosaic


def test_calculate_gndvi_values_and_nodata():
    green = np.array([[0.2, 0.0, np.nan, -0.1]], dtype=np.float32)
    nir = np.array([[0.8, 0.0, 0.5, 0.5]], dtype=np.float32)
    res = calculate_gndvi(green, nir)
    assert res.dtype == np.float32
    assert res[0, 0] == pytest.approx(0.6, abs=1e-6)
    assert res[0, 1] == GNDVI_NODATA
    assert res[0, 2] == GNDVI_NODATA
    assert res[0, 3] == GNDVI_NODATA


def test_calculate_savi_soil_factor_and_nodata():
    red = np.array([[0.2, 0.0]], dtype=np.float32)
    nir = np.array([[0.8, 0.0]], dtype=np.float32)
    # SAVI with L=0.5: ((0.8 - 0.2) / (0.8 + 0.2 + 0.5)) * 1.5 = (0.6 / 1.5) * 1.5 = 0.6
    res = calculate_savi(red, nir, soil_factor=0.5)
    assert res[0, 0] == pytest.approx(0.6, abs=1e-6)
    assert res[0, 1] == SAVI_NODATA

    # SAVI with L=0.0 must equal NDVI on valid pixels
    ndvi = calculate_ndvi(red, nir)
    savi_zero = calculate_savi(red, nir, soil_factor=0.0)
    assert savi_zero[0, 0] == pytest.approx(ndvi[0, 0], abs=1e-6)

    with pytest.raises(ValueError, match="soil_factor"):
        calculate_savi(red, nir, soil_factor=1.5)


def test_analyze_mosaic_exports_gndvi_savi_and_legend_preview(tmp_path):
    mosaic_path = tmp_path / "demo.tif"
    create_demo_mosaic(mosaic_path)
    out_dir = tmp_path / "maps"

    cfg = {
        "indices": {
            "red_band": 1,
            "green_band": 2,
            "nir_band": 3,
            "vegetation_threshold": 0.2,
            "brightness_min": 0.03,
            "reflectance_scale": 1.0,
            "export_gndvi": True,
            "export_savi": True,
            "savi_soil_factor": 0.5,
        },
        "grid": {"cell_size_m": 1.0},
    }
    res = analyze_mosaic(mosaic_path, out_dir, config=cfg, survey_id="s-1", plot_id="p-1")
    assert (out_dir / "gndvi.tif").is_file()
    assert (out_dir / "savi.tif").is_file()
    assert (out_dir / "ndvi_preview.png").is_file()

    with rasterio.open(mosaic_path) as src, rasterio.open(out_dir / "gndvi.tif") as gndvi_ds, rasterio.open(out_dir / "savi.tif") as savi_ds:
        assert gndvi_ds.crs == src.crs
        assert gndvi_ds.transform == src.transform
        assert savi_ds.crs == src.crs
        assert savi_ds.transform == src.transform

    with Image.open(res["paths"]["preview"]) as img:
        assert img.width > 100 and img.height > 100
