# HƯỚNG DẪN BÀN GIAO DỮ LIỆU TỪ NHÓM B SANG NHÓM C (AGRISCAN)

> Tài liệu này quy định **hợp đồng dữ liệu (Data Contract)**, danh mục tệp sản phẩm, quy trình chuyển giao và checklist nghiệm thu giữa **Nhóm B (Xử lý ảnh & Phân tích)** và **Nhóm C (Backend, Database & Frontend)**.

---

## 1. Nguyên tắc bàn giao

1. **Không đẩy dữ liệu lớn lên GitHub**: Các tệp ảnh RAW, GeoTIFF (`orthomosaic.tif`, `ndvi.tif`, `*_mask.tif`), mảng `.npy` và thư mục `processing/output/` không được commit lên Git. Chuyển giao qua thư mục lưu trữ dùng chung (Drive/NAS/Storage nội bộ) hoặc tải trực tiếp qua API của Nhóm C.
2. **Không truyền đường dẫn ổ đĩa cục bộ cho Backend**: Nhóm B không gửi đường dẫn máy cá nhân (vd `D:\...`) để Backend tự đọc. Mọi dữ liệu phải được gửi dạng tệp upload (`multipart/form-data`) để Backend kiểm tra và tự sinh đường dẫn lưu trữ trong `AgriScan-Storage/`.
3. **Thống nhất hệ tọa độ (CRS)**:
   - Tất cả tệp **GeoJSON** (`grid.geojson`, `alerts.geojson`) sử dụng hệ tọa độ địa lý **WGS84 (`EPSG:4326`)** (kinh độ, vĩ độ) để lưu trực tiếp vào PostGIS (`SRID 4326`) và hiển thị trên Leaflet/MapLibre.
   - Tất cả tệp **GeoTIFF** (`orthomosaic.tif`, `ndvi.tif`, `*_mask.tif`, `grid_id.tif`) sử dụng hệ tọa độ chiếu theo mét (**UTM**, vd `EPSG:32648` / `EPSG:32649`) để đảm bảo tính toán diện tích và ô lưới chính xác.
4. **Ranh giới khoa học**: Mọi cảnh báo trong `alerts.geojson` là **vùng cần kiểm tra thực địa (sàng lọc)**, tuyệt đối không hiển thị thành chẩn đoán bệnh trên giao diện Web. Dữ liệu thử nghiệm từ `agriscan demo` phải gắn nhãn `DEMO/MOCK` trên giao diện, không trộn với khảo sát thật.

---

## 2. Cấu trúc gói kết quả bàn giao

Mỗi đợt khảo sát sau khi chạy pipeline Nhóm B sẽ tạo ra **một thư mục đầu ra duy nhất** tại `processing/output/<ten-khao-sat>/` (hoặc thư mục chỉ định bởi `--output`):

```text
<ten-khao-sat>/
├── manifest.json                 # Danh mục tổng & ánh xạ đường dẫn tương đối cho Backend
├── summary.json                  # Processing Report (thống kê tổng, trạng thái, chất lượng)
├── workflow.yaml                 # Bản sao cấu hình thực chạy (đảm bảo tái lập)
├── validation.json               # Kết quả kiểm tra đầu vào từ Nhóm A (khi chạy từ RAW)
├── preprocessing.json            # Báo cáo tiền xử lý bức xạ & danh sách ảnh bị loại
├── mosaic_quality.json           # Báo cáo chất lượng ghép ảnh Orthomosaic
├── maps/
│   ├── orthomosaic.tif           # Ảnh đa phổ 3 băng (red, green, nir), float32, UTM
│   ├── ndvi.tif                  # Raster chỉ số NDVI, float32, UTM
│   ├── vegetation_mask.tif       # Mặt nạ thực vật (uint8: 0/1, nodata=255)
│   ├── shadow_mask.tif           # Mặt nạ bóng râm (uint8: 0/1, nodata=255)
│   ├── bare_soil_mask.tif        # Mặt nạ đất trống (uint8: 0/1, nodata=255)
│   ├── grid_id.tif               # Raster mã ô lưới (uint32, nodata=0)
│   ├── grid.geojson              # Danh sách các ô lưới phân tích (WGS84 EPSG:4326)
│   ├── statistics.json           # Thống kê chỉ số theo từng ô lưới (JSON)
│   ├── statistics.csv            # Thống kê chỉ số theo từng ô lưới (CSV)
│   └── ndvi_preview.png          # Ảnh màu xem nhanh NDVI (chỉ để xem trước)
└── alerts/
    ├── alerts.geojson            # Danh sách cảnh báo bất thường + Polygon WGS84
    ├── alerts.csv                # Bảng cảnh báo dạng CSV
    └── anomaly_report.json       # Báo cáo chi tiết quá trình phát hiện bất thường
```

---

## 3. Quy ước kỹ thuật của từng loại tệp

### 3.1. Tệp Raster (GeoTIFF)

| Tệp | Số băng | Thứ tự băng | Kiểu dữ liệu | NoData | CRS | Ghi chú |
| :--- | :---: | :--- | :---: | :---: | :---: | :--- |
| `maps/orthomosaic.tif` | 3 | `1: red`, `2: green`, `3: nir` | `float32` | `-9999.0` | UTM (mét) | Lưu file/object storage, không lưu pixel vào DB |
| `maps/ndvi.tif` | 1 | `1: ndvi` | `float32` | `-9999.0` | UTM (mét) | Giá trị hợp lệ trong `[-1.0, 1.0]` |
| `maps/vegetation_mask.tif` | 1 | `1: vegetation_mask` | `uint8` | `255` | UTM (mét) | `1` = thực vật, `0` = không phải thực vật |
| `maps/shadow_mask.tif` | 1 | `1: shadow_mask` | `uint8` | `255` | UTM (mét) | `1` = bóng râm |
| `maps/bare_soil_mask.tif` | 1 | `1: bare_soil_mask` | `uint8` | `255` | UTM (mét) | `1` = đất trống |
| `maps/grid_id.tif` | 1 | `1: grid_id` | `uint32` | `0` | UTM (mét) | Liên kết `raster_id` trong `statistics.json` |

### 3.2. Ánh xạ Schema giữa file Nhóm B và Database Nhóm C

> **Lưu ý quan trọng về khóa chính (`UUID`)**: Nhóm B xuất các mã định danh dạng chuỗi (`survey_id`, `plot_id`, `unit_code`). Khi import vào PostgreSQL/PostGIS, **Backend Nhóm C ánh xạ các mã chuỗi này sang khóa chính `UUID`** của các bảng tương ứng.

#### A. Bảng `surveys` ← `manifest.json` & `summary.json`
Khối `platform_survey` trong `manifest.json`:
```json
{
  "survey_code": "survey_2026-11-02_plot-A_001",
  "processing_status": "COMPLETED",
  "metadata_path": "summary.json",
  "orthomosaic_path": "maps/orthomosaic.tif",
  "ndvi_path": "maps/ndvi.tif"
}
```
- Backend cập nhật `processing_status = "COMPLETED"` và lưu đường dẫn tệp sau khi lưu vào `AgriScan-Storage/`.

#### B. Bảng `analysis_units` ← `maps/grid.geojson`
Mỗi `Feature` trong `maps/grid.geojson`:
- `properties.unit_code` → `analysis_units.unit_code` (định dạng ổn định `<plot_id>:<col>:<row>`, unique theo `(plot_id, unit_code)`).
- `geometry` (Polygon WGS84) → `analysis_units.geometry` (`GEOMETRY(POLYGON, 4326)`).
- `properties.center_point` (Point WGS84) → `analysis_units.center_point` (`GEOMETRY(POINT, 4326)`).
- `properties.area_m2` → `analysis_units.area_m2`.

#### C. Bảng `index_values` ← `maps/statistics.json` (mảng `records`)
| Trường trong `statistics.json` | Cột bảng `index_values` | Kiểu dữ liệu | Ý nghĩa |
| :--- | :--- | :---: | :--- |
| `survey_id` | `survey_id` (map sang UUID) | string → UUID | Mã đợt khảo sát |
| `unit_code` | `unit_id` (map sang UUID) | string → UUID | Mã đơn vị phân tích |
| `index_name` | `index_name` | string | `"NDVI"` (sau này thêm `"GNDVI"`, `"SAVI"`) |
| `mean_value` | `mean_value` | double / null | Giá trị NDVI trung bình trên pixel thực vật |
| `median_value` | `median_value` | double / null | Trung vị |
| `std_value` | `std_value` | double / null | Độ lệch chuẩn |
| `min_value` | `min_value` | double / null | Nhỏ nhất |
| `max_value` | `max_value` | double / null | Lớn nhất |
| `pixel_count` | `pixel_count` | integer | Số pixel thực vật hợp lệ trong ô |

#### D. Bảng `alerts` ← `alerts/alerts.geojson`
Mỗi `Feature` trong `alerts/alerts.geojson` tuân thủ cấu trúc chuẩn:
```json
{
  "type": "Feature",
  "geometry": {
    "type": "Polygon",
    "coordinates": [[[108.0001, 13.7001], [108.0002, 13.7001], [108.0002, 13.7002], [108.0001, 13.7002], [108.0001, 13.7001]]]
  },
  "properties": {
    "alert_code": "ALT-A1B2C3D4E5F60708",
    "survey_id": "survey_2026-11-02_plot-A_001",
    "plot_id": "plot-A",
    "unit_id": "plot-A:684000:1198000",
    "unit_code": "plot-A:684000:1198000",
    "unit_ids": ["plot-A:684000:1198000"],
    "index_name": "NDVI",
    "observed_value": 0.2512,
    "reference_value": 0.35,
    "anomaly_type": "absolute",
    "severity": "high",
    "priority_score": 85.4,
    "priority_rank": 1,
    "status": "PENDING",
    "reason": "Vegetation mean NDVI 0.2512 is below the experimental threshold 0.3500; field inspection required."
  }
}
```

| Trường trong `alerts.geojson` | Cột bảng `alerts` | Giá trị hợp lệ |
| :--- | :--- | :--- |
| `properties.alert_code` | `alert_code` | Chuỗi duy nhất `ALT-...` |
| `properties.anomaly_type` | `anomaly_type` | `absolute` / `spatial` / `temporal` |
| `properties.index_name` | `index_name` | `NDVI` / `GNDVI` / `SAVI` |
| `properties.observed_value` | `observed_value` | Số thực |
| `properties.reference_value` | `reference_value` | Số thực hoặc `null` |
| `properties.severity` | `severity` | `low` / `medium` / `high` |
| `properties.priority_score` | `priority_score` | `0.0` – `100.0` |
| `properties.status` | `status` | Mặc định `"PENDING"` |
| `properties.reason` | `reason` | Chuỗi mô tả lý do sàng lọc |
| `geometry` | `geometry` | `Polygon` hoặc `MultiPolygon` WGS84 (không được rỗng) |

---

## 4. Quy trình bàn giao từng bước

### Bước 1: Nhóm B tạo gói kết quả đầu ra
- **Tạo bộ dữ liệu mẫu để Nhóm C tích hợp sớm (chưa cần ảnh thật)**:
  - Trên Linux/WSL:
    ```bash
    processing/.venv/bin/agriscan demo --output processing/output/demo
    ```
  - Hoặc chạy trên bộ dữ liệu khảo sát thật:
    ```bash
    processing/.venv/bin/agriscan process --input assets/survey_2026-11-02 --output processing/output/survey_2026-11-02_plot-A_001 --experimental
    ```
- **Kiểm tra trước khi gửi**:
  1. Đảm bảo `summary.json` có `"status": "completed"`.
  2. Đảm bảo tất cả đường dẫn trong `manifest.json` đều là đường dẫn tương đối và tệp tồn tại thực tế.
  3. Mở nhanh `maps/ndvi.tif`, `maps/grid.geojson` và `alerts/alerts.geojson` trong **QGIS** để xác nhận đúng vị trí địa lý và không có geometry rỗng/lỗi.

### Bước 2: Chuyển giao cho Nhóm C
Có 2 hình thức theo tiến độ triển khai:

#### Cách 1: Gửi gói nén (Giai đoạn phát triển & test ban đầu)
- Nén toàn bộ thư mục `processing/output/<ten-khao-sat>/` thành tệp `<survey_id>_processed.zip` và tải lên kho lưu trữ dùng chung của nhóm (Google Drive / ổ đĩa chung).
- Gửi kèm thông tin tóm tắt cho Nhóm C: `survey_id`, `plot_id`, chế độ xử lý (`demo` / `experimental` / `calibrated`), số ô lưới, số cảnh báo và các lưu ý (`warnings` trong `summary.json`).

#### Cách 2: Upload trực tiếp qua REST API Backend (Giai đoạn tích hợp hệ thống)
Khi Nhóm C hoàn thiện endpoint tiếp nhận kết quả:
```http
POST /api/surveys/{id}/processing-results
Content-Type: multipart/form-data
```
Gửi các part tệp tương ứng từ thư mục đầu ra của Nhóm B:

| Tên field (`form-data`) | Tệp nguồn từ Nhóm B | Bắt buộc |
| :--- | :--- | :---: |
| `orthomosaic` | `maps/orthomosaic.tif` | Có |
| `ndvi` | `maps/ndvi.tif` | Có |
| `vegetationMask` | `maps/vegetation_mask.tif` | Nên có |
| `grid` | `maps/grid.geojson` | Có (nếu tạo unit tự động) |
| `statistics` | `maps/statistics.json` (hoặc `statistics.csv`) | Có |
| `alerts` | `alerts/alerts.geojson` | Có |
| `processingReport` | `summary.json` | Có |

Backend Nhóm C sau khi nhận request sẽ:
1. Xác thực `survey` tồn tại và chống nhập trùng.
2. Lưu các tệp raster lớn vào `AgriScan-Storage/plots/<plot_id>/surveys/<survey_id>/`.
3. Parse `grid.geojson`, `statistics.json`, `alerts.geojson` để lưu vào PostgreSQL/PostGIS (`analysis_units`, `index_values`, `alerts`).
4. Cập nhật trạng thái survey thành `COMPLETED` và trả về import report.

---

## 5. Checklist nghiệm thu bàn giao B → C

Đánh dấu đầy đủ các mục dưới đây trước khi chốt bàn giao một đợt khảo sát:

- [ ] `manifest.json` và `summary.json` hợp lệ, trạng thái `completed`.
- [ ] `maps/orthomosaic.tif` và `maps/ndvi.tif` mở được bình thường, có đầy đủ CRS (UTM), `transform`, `NoData = -9999.0` và kiểu `float32`.
- [ ] `maps/grid.geojson` và `alerts/alerts.geojson` đúng chuẩn GeoJSON WGS84 (`EPSG:4326`), không có `geometry` rỗng hoặc `NaN`/`Infinity`.
- [ ] Số lượng ô lưới trong `maps/statistics.json` khớp với số Feature trong `maps/grid.geojson`.
- [ ] Các trường bắt buộc trong `alerts/alerts.geojson` (`alert_code`, `survey_id`, `unit_code`, `index_name`, `observed_value`, `reference_value`, `anomaly_type`, `severity`, `priority_score`, `status`, `reason`) khớp 100% với DTO/Entity của Backend Nhóm C.
- [ ] Backend Nhóm C import thành công không lỗi và đếm đúng số `analysis_units`, `index_values`, `alerts` trong Database.
- [ ] Frontend Nhóm C hiển thị đúng lớp bản đồ, danh sách cảnh báo theo thứ tự `priority_score` và bấm vào cảnh báo focus đúng vị trí Polygon trên bản đồ (đối chiếu khớp với QGIS).
- [ ] Không có tệp `.RAW`, `.tif`, hay thư mục `output/` nào bị commit nhầm lên Git.
