"""Chạy pipeline Nhóm B trên Orthomosaic thật (Lab 5) để xuất gói bàn giao đầy đủ cho Nhóm C.

Đầu ra chuẩn trong thư mục đích (khớp 100% API `POST /api/surveys/{surveyId}/processing-results` của Nhóm C):
- maps/orthomosaic.tif (3-band float32 relative_signal R/G/NIR)
- maps/ortho_preview.png (RGBA PNG nền trong suốt khớp khung tọa độ cho Leaflet)
- maps/ndvi.tif + maps/ndvi_preview.png
- maps/vegetation_mask.tif
- maps/grid.geojson (EPSG:4326) + maps/statistics.json + maps/statistics.csv
- alerts/alerts.geojson (EPSG:4326) + alerts/alerts.csv
- plot_boundary.geojson (EPSG:4326 Polygon ranh giới vùng trồng cho POST /api/plots)
- summary.json + manifest.json + workflow.yaml
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
import shutil
import tempfile

import numpy as np
from PIL import Image
from pyproj import Transformer
import rasterio
from rasterio.warp import transform_bounds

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


def _export_ortho_preview_and_boundary(
    ortho_tif: Path,
    preview_png: Path,
    boundary_geojson: Path,
    *,
    plot_id: str,
    plot_name: str,
    crop_type: str,
) -> dict:
    """Xuất maps/ortho_preview.png (RGBA khớp khung tọa độ cho Leaflet) và plot_boundary.geojson (EPSG:4326)."""
    with rasterio.open(ortho_tif) as src:
        arr = src.read((1, 2, 3)).astype("float32")
        valid = np.all(arr != -9999.0, axis=0) & np.all(np.isfinite(arr), axis=0)

        # Chuẩn hóa hiển thị 2%–98% riêng cho lớp preview trực quan (không thay đổi GeoTIFF gốc)
        rgb = np.zeros((arr.shape[1], arr.shape[2], 3), dtype=np.uint8)
        if np.any(valid):
            for c in range(3):
                band = arr[c]
                lo = float(np.percentile(band[valid], 2))
                hi = float(np.percentile(band[valid], 98))
                denom = max(hi - lo, 1e-6)
                scaled = np.clip((band - lo) / denom * 255.0, 0, 255).astype(np.uint8)
                scaled[~valid] = 0
                rgb[:, :, c] = scaled
        alpha = np.where(valid, 255, 0).astype(np.uint8)
        rgba = np.dstack([rgb, alpha])
        img = Image.fromarray(rgba, mode="RGBA")
        # Giữ tối đa 1600px cạnh dài để Leaflet tải mượt mà vẫn giữ nguyên tỷ lệ khung tọa độ
        max_side = max(img.width, img.height)
        if max_side > 1600:
            ratio = 1600.0 / max_side
            img = img.resize((int(round(img.width * ratio)), int(round(img.height * ratio))), Image.Resampling.BILINEAR)
        preview_png.parent.mkdir(parents=True, exist_ok=True)
        img.save(preview_png, optimize=True)

        west, south, east, north = transform_bounds(src.crs, "EPSG:4326", *src.bounds, densify_pts=21)
        poly = [
            [round(west, 7), round(south, 7)],
            [round(east, 7), round(south, 7)],
            [round(east, 7), round(north, 7)],
            [round(west, 7), round(north, 7)],
            [round(west, 7), round(south, 7)],
        ]
        fc = {
            "type": "FeatureCollection",
            "features": [
                {
                    "type": "Feature",
                    "properties": {
                        "plot_id": plot_id,
                        "name": plot_name,
                        "crop_type": crop_type,
                        "camera_filter": "RGN",
                        "crs": "EPSG:4326",
                    },
                    "geometry": {"type": "Polygon", "coordinates": [poly]},
                }
            ],
        }
        boundary_geojson.write_text(json.dumps(fc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        return {"wgs84_bounds": [round(west, 7), round(south, 7), round(east, 7), round(north, 7)]}


def main() -> int:
    ap = argparse.ArgumentParser(description="Xuất gói bàn giao Nhóm B -> Nhóm C từ Orthomosaic thật")
    ap.add_argument("--odm-ortho", type=Path, required=True, help="Đường dẫn tới odm_orthophoto.tif từ Lab 5")
    ap.add_argument("--survey-id", required=True, help="Mã đợt khảo sát (vd: survey_2026-12-19_saidat_bo4)")
    ap.add_argument("--plot-id", required=True, help="Mã lô/vườn (vd: plot-saidat-01)")
    ap.add_argument("--plot-name", default="Vườn thực nghiệm AgriScan", help="Tên vùng trồng hiển thị trên Web")
    ap.add_argument("--crop-type", default="Cây trồng thực nghiệm", help="Loại cây trồng")
    ap.add_argument("--output", type=Path, required=True, help="Thư mục đầu ra gói bàn giao Nhóm C")
    ap.add_argument("--scale", type=float, default=10000.0, help="Hệ số quy đổi TIFF đầu vào (mặc định 10000)")
    args = ap.parse_args()

    out_dir = args.output.resolve()
    if out_dir.exists():
        shutil.rmtree(out_dir)
    with tempfile.TemporaryDirectory() as td:
        canonical = _prepare_canonical_float32_mosaic(
            args.odm_ortho.resolve(), Path(td) / "canonical_float32.tif", scale=args.scale
        )
        report = analyze_existing(
            canonical,
            survey_id=args.survey_id,
            plot_id=args.plot_id,
            output_dir=out_dir,
            experimental=True,
        )

    ortho_out = out_dir / "maps" / "orthomosaic.tif"
    preview_out = out_dir / "maps" / "ortho_preview.png"
    boundary_out = out_dir / "plot_boundary.geojson"
    extra = _export_ortho_preview_and_boundary(
        ortho_out,
        preview_out,
        boundary_out,
        plot_id=args.plot_id,
        plot_name=args.plot_name,
        crop_type=args.crop_type,
    )

    # Cập nhật đường dẫn ortho_preview & plot_boundary vào manifest.json cho Nhóm C tiện đọc
    manifest_p = out_dir / "manifest.json"
    if manifest_p.is_file():
        manifest = json.loads(manifest_p.read_text(encoding="utf-8"))
        manifest["paths"]["ortho_preview"] = "maps/ortho_preview.png"
        manifest["paths"]["plot_boundary"] = "plot_boundary.geojson"
        manifest["wgs84_bounds"] = extra["wgs84_bounds"]
        manifest_p.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    print(
        f"[OK] {args.survey_id}: grid_units={report['grid_unit_count']}, "
        f"alerts={report['anomalies']['alert_count']}, "
        f"preview=maps/ortho_preview.png, boundary=plot_boundary.geojson, output={out_dir}"
    )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
