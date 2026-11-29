# Nhóm B — RAW → bản đồ → cảnh báo

Lệnh dưới chạy **tại thư mục gốc repo**, Linux, Python 3.10+, Docker hoạt động (`docker info`). Khuyến nghị RAM 16 GB, đĩa trống tùy số ảnh.

## Chạy test nhanh (tạm tắt ghép ảnh ODM)

> **Lưu ý nhánh hiện tại**: bước ghép ảnh ODM (Docker) đang được **tạm thời comment** để test thẳng pipeline hiệu chuẩn → NDVI → tách đất/bóng → chia ô lưới → cảnh báo A/B trên ảnh RAW. Không cần chạy Docker ở bước này.

### 1. Chuẩn bị ảnh đầu vào (`assets/`)
1. Tạo thư mục `assets/raw/` tại **thư mục gốc repo** (nếu đã có ảnh test cũ thì xóa sạch `assets/raw/*` trước).
2. Tải bộ ảnh MAPIR Survey3W RGN (gồm các cặp `.RAW` + `.JPG` cùng tên/cùng lần chụp) và chép toàn bộ vào `assets/raw/`.
3. Tạo/kiểm tra file `assets/metadata.json` tại `assets/metadata.json` (cập nhật `survey_id`, `plot_id`, `datetime_start`, `datetime_end`, `image_count` bằng số lượng file `.RAW` trong `assets/raw/`, giữ nguyên `camera.model: "MAPIR Survey3W"`, `camera.filter: "RGN"`).

### 2. Cài môi trường & chạy 1 lệnh
Chạy tại **thư mục gốc repo** (Linux):

```bash
python -m venv processing/.venv
processing/.venv/bin/python -m pip install -e ./processing

# Kiểm tra đầu vào hợp lệ
processing/.venv/bin/agriscan validate assets

# Chạy toàn bộ pipeline từ thư mục ảnh thô ra bản đồ & cảnh báo
processing/.venv/bin/agriscan process --input assets --experimental
```

Chạy thử trên dữ liệu mẫu (có sẵn vùng cây yếu để xem cảnh báo A/B):
```bash
processing/.venv/bin/agriscan demo
```

### 3. Xem kết quả đầu ra
- Kết quả ảnh thật nằm trong `processing/output/assets/` (hoặc `processing/output/demo/` nếu chạy `demo`):
  - `manifest.json`, `summary.json`: tổng hợp kết quả, thống kê pixel/lưới và thông tin `platform_survey` cho backend.
  - `maps/ndvi_preview.png`: ảnh xem nhanh bản đồ NDVI.
  - `maps/ndvi.tif`, `maps/*_mask.tif`, `maps/grid_id.tif`: raster NDVI, mặt nạ thực vật/bóng/đất trống và ô lưới.
  - `maps/grid.geojson`, `maps/statistics.csv`, `maps/statistics.json`: thống kê từng ô lưới (đã kèm `unit_code`, `center_point`, `index_name`, `mean_value`, `pixel_count` khớp schema backend).
  - `alerts/alerts.geojson`, `alerts/alerts.csv`: danh sách cảnh báo Phương pháp A/B đã xếp hạng ưu tiên.

---

## Cài một lần (khi bật lại ghép ảnh ODM)

```bash
python -m venv processing/.venv
processing/.venv/bin/python -m pip install -e ./processing
docker pull opendronemap/odm:3.5.6
```

## Chạy ảnh nhóm A

Đặt `metadata.json` trong `assets/`, ảnh MAPIR Survey3W **RGN** trong `assets/raw/`. Giữ RAW + JPG đi kèm có GPS/EXIF; không đổi tên làm mất cặp ảnh. Cần ít nhất 3 vị trí có ảnh cùng cảnh, đủ chồng lấn. JPG chỉ cung cấp metadata, không tính NDVI từ JPG.

```bash
processing/.venv/bin/agriscan process --input assets --experimental
```

Tùy chọn: `--output processing/output/khao-sat`, `--boundary assets/plot.geojson` (Polygon WGS84), `--config processing/configs/workflow.yaml`.

Sửa `processing/configs/workflow.yaml`: `grid.cell_size_m` (mặc định 1 m), `anomaly.absolute_threshold` (A, NDVI <0.35), `anomaly.spatial_z_threshold` (B, z-score <-1.5 trong cùng plot), trọng số `anomaly.ranking`. Truyền `--config` để dùng file đã sửa; không truyền dùng cấu hình mặc định đóng gói.

`--experimental`: chưa có tấm chuẩn, chỉ sàng lọc NDVI tương đối; ngưỡng cần kiểm chứng thực địa. Chưa xác minh sai số phản xạ <5%, không so sánh khác buổi, không kết luận bệnh cây.

## Lấy kết quả cho nhóm C

Trong `processing/output/assets/` (hoặc `--output`):

- `manifest.json`: đường dẫn tương đối tới toàn bộ sản phẩm.
- `maps/orthomosaic.tif`, `ndvi.tif`, các mask đất/bóng/thực vật và raster ID ô.
- `maps/grid.geojson`, bảng thống kê ô CSV/JSON; `maps/ndvi_preview.png` xem nhanh.
- `alerts/alerts.geojson`, `alerts.csv`: A/B, mức cảnh báo và điểm ưu tiên 0–100.
- `summary.json`, `preprocessing.json`, `workflow.yaml`, `logs/`: chất lượng, ảnh bị loại và cấu hình thực chạy.

GeoJSON WGS84; raster CRS chiếu theo mét. Nhóm C ánh xạ mã survey/plot/unit sang UUID backend trước khi nhập; pipeline xuất file, chưa tự gọi API.

Chạy lại cùng đầu vào ghi đè **một bộ** kết quả khi thành công; lỗi giữ kết quả trước. Thư mục chứa file tự thêm sẽ không bị ghi đè. Dữ liệu/output bị ignore, cấu hình và code được commit.

## Chạy thử / kiểm tra lỗi

```bash
processing/.venv/bin/agriscan demo
processing/.venv/bin/agriscan validate assets
```

Demo dùng dữ liệu giả, xuất `processing/output/demo/`, không chạy ODM. Nếu ảnh thật lỗi, xem `processing/output/assets.failure.json`: thiếu GPS cần JPG đi kèm; ảnh thiếu overlap/tách khối cần bộ ảnh cùng cảnh; thiếu RAM giảm `mosaicking.max_concurrency`/`pc_quality`. Không xuất cảnh báo khi bản ghép không đạt ≥90% ảnh đã chuẩn bị. Không có biên plot thì chưa kiểm chứng vùng hổng ngoài footprint.

Có orthomosaic tuyến tính R/G/NIR float32 hợp lệ, tag `units=relative_signal`, `band_order=red,green,nir`:

```bash
processing/.venv/bin/agriscan analyze duong-dan/orthomosaic.tif --survey-id survey-001 --plot-id plot-A --experimental
```

Kiểm tra code (không cần Docker):

```bash
processing/.venv/bin/python -m pip install -e './processing[dev]'
processing/.venv/bin/python -m pytest processing/tests -q
```

ODM ghim [3.5.6](https://github.com/OpenDroneMap/ODM/releases/tag/v3.5.6); quy ước GPS: [geo.txt](https://docs.opendronemap.org/geo/).
