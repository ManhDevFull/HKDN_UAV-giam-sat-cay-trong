"""Chạy pipeline Nhóm B trên Orthomosaic thật (Lab 5) để xuất gói bàn giao chuẩn cho Nhóm C.

Đầu ra chuẩn trong thư mục đích (khớp hợp đồng API Nhóm B -> Nhóm C):
- maps/orthomosaic.tif (3-band float32 relative_signal R/G/NIR)
- maps/ndvi.tif + maps/ndvi_preview.png
- alerts/alerts.geojson (EPSG:4326) + alerts/alerts.csv
- summary.json + manifest.json + workflow.yaml
"""

from __future__ import annotations

import argparse
from pathlib import Path
import tempfile

import numpy as np
import rasterio

from agriscan.pipeline.runner import analyze_existing


def _prepare_canonical_float32_mosaic(source_odm_tif: Path, dest_tif: Path, scale: float = 10000.0) -> Path:
    """Chuyển Orthomosaic uint16 từ OpenDroneMap (scale=10000) sang GeoTIFF 3-band float32 chuẩn Nhóm B."""
    dest_tif.parent.mkdir(parents=True, exist_ok=True)
    with rasterio.open(source_odm_tif) as src:
        profile = src.profile.copy()
        profile.update(
            count=3,
            dtype="float32",
            nodata=-9999.0,
            compress="deflate",
            predictor=3,
            tiled=True,
            blockxsize=256,
            blockysize=256,
            BIGTIFF="IF_SAFER",
        )
        profile.pop("photometric", None)
        with rasterio.open(dest_tif, "w", **profile) as dst:
            for _, window in src.block_windows(1):
                raw = src.read((1, 2, 3), window=window).astype("float32")
                valid = np.all(src.read_masks((1, 2, 3), window=window) > 0, axis=0)
                if src.count >= 4:
                    valid &= src.read(4, window=window) > 0
                vals = raw / float(scale)
                valid &= np.all(np.isfinite(vals), axis=0) & np.any(raw > 0, axis=0)
                vals[:, ~valid] = -9999.0
                dst.write(vals, window=window)
            for idx, name in enumerate(("red", "green", "nir"), start=1):
                dst.set_band_description(idx, name)
            dst.update_tags(
                units="relative_signal",
                radiometry="experimental",
                reference_type="tu-che",
                band_order="red,green,nir",
                cross_survey_comparison="false",
                source_scale=str(scale),
            )
    return dest_tif


def main() -> int:
    ap = argparse.ArgumentParser(description="Xuất gói bàn giao Nhóm B -> Nhóm C từ Orthomosaic thật")
    ap.add_argument("--odm-ortho", type=Path, required=True, help="Đường dẫn tới odm_orthophoto.tif từ Lab 5")
    ap.add_argument("--survey-id", required=True, help="Mã đợt khảo sát (vd: survey_2026-12-19_saidat_004)")
    ap.add_argument("--plot-id", required=True, help="Mã lô/vườn (vd: plot-saidat-01)")
    ap.add_argument("--output", type=Path, required=True, help="Thư mục đầu ra gói bàn giao Nhóm C")
    ap.add_argument("--scale", type=float, default=10000.0, help="Hệ số quy đổi TIFF đầu vào (mặc định 10000)")
    args = ap.parse_args()

    with tempfile.TemporaryDirectory() as td:
        canonical = _prepare_canonical_float32_mosaic(
            args.odm_ortho.resolve(), Path(td) / "canonical_float32.tif", scale=args.scale
        )
        report = analyze_existing(
            canonical,
            survey_id=args.survey_id,
            plot_id=args.plot_id,
            output_dir=args.output.resolve(),
            experimental=True,
        )
    print(
        f"[OK] {args.survey_id}: grid_units={report['grid_unit_count']}, "
        f"alerts={report['anomalies']['alert_count']}, output={args.output.resolve()}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
