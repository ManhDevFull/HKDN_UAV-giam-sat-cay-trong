# BÀN GIAO NHÓM B SANG NHÓM C — DỰ ÁN AGRISCAN

> Tài liệu này tổng hợp **danh sách đầy đủ các chức năng Nhóm B đã hoàn thành**, **gói dữ liệu bàn giao sang Nhóm C** (Data Contract) và **hướng dẫn chi tiết cách Nhóm C sử dụng** để tích hợp vào Backend (Spring Boot + PostgreSQL/PostGIS) và Frontend (ReactJS + Bản đồ).

---

## 1. Danh sách các chức năng Nhóm B đã hoàn thành

### 1.1. Các chức năng lõi trên nhánh chính của Nhóm B (`processing/`)
1. **Kiểm tra hợp đồng đầu vào A → B (`agriscan validate`)**:
   - Đọc và kiểm tra schema `metadata.json` (`survey_id`, `plot_id`, thời gian ISO 8601, `acquisition_method`, `camera.model/filter/bands`).
   - Quét thư mục `raw/` phát hiện file hỏng/0-byte, trùng lặp SHA-256, lệch cặp `.RAW`/`.JPG`, thiếu ảnh tấm chuẩn và đọc EXIF/GPS từ ảnh `.JPG`.
2. **Giải mã RAW 12-bit MAPIR Survey3W & Tách 3 kênh phổ (`read-raw`, `extract-bands`)**:
   - Giải nén trực tiếp định dạng nhị phân 12-bit packed headerless (`18,000,000 bytes` → `3000×4000` `uint16`).
   - Tách 3 kênh phổ `Red (660nm)`, `Green (550nm)`, `NIR (850nm)` ra file `.tif` (hỗ trợ cả độ phân giải Bayer gốc `1500×2000` và nội suy `--full-res` `3000×4000`).
3. **Tiền xử lý bức xạ & Khử tối góc (`calibration/preprocess.py`, `processing/radiometry.py`)**:
   - Ghép cặp `.RAW` với `.JPG` đi kèm lấy EXIF thời gian phơi sáng, ISO và tọa độ GPS.
   - Khử tối góc (vignetting) bằng ma trận đa thức Chebyshev chuẩn nhà sản xuất (`survey3w.json`) và chuẩn hóa phơi sáng.
4. **Ghép ảnh trực giao & Cổng kiểm định chất lượng (`mosaicking/odm_runner.py`, `mosaic_quality.py`)**:
   - Tích hợp OpenDroneMap (`opendronemap/odm:3.5.6`) bảo toàn 3 băng đa phổ `Red/Green/NIR` và kiểm tra tiêu chí ghép `≥ 90%` ảnh, không tách khối.
5. **Tính chỉ số NDVI, Tách nền & Chia ô lưới mét (`indices/ndvi.py`, `masking.py`, `statistics.py`)**:
   - Tính NDVI (`float32`, `NoData = -9999.0`), tách riêng 3 lớp mặt nạ: **Thực vật** (`NDVI > 0.2`), **Đất trống** (`NDVI ≤ 0.2`), **Bóng râm** (`Red + NIR < 0.03`).
   - Chia ô lưới mét cố định (`1.0m × 1.0m`, neo theo tọa độ UTM) với mã `unit_code` ổn định `<plot_id>:<col>:<row>` và tính thống kê (`mean`, `median`, `std`, `min`, `max`, `p10`, `p90`, `pixel_count`) chỉ trên pixel thực vật.
6. **Phát hiện bất thường (Phương pháp A & B), Gom cụm & Xếp hạng ưu tiên (`anomalies/`)**:
   - **Phương pháp A (Ngưỡng tuyệt đối)**: Cảnh báo các ô thực vật có `mean_ndvi < 0.35`.
   - **Phương pháp B (Dị thường không gian)**: Tính Z-score so với toàn vườn trong cùng đợt khảo sát; cảnh báo khi `z < -1.5`.
   - **Gom cụm & Xếp hạng**: Gộp các ô cảnh báo liền cạnh (4 hướng) thành một Polygon, tính `priority_score` (`0–100`) theo trọng số (`0.7` độ lệch + `0.2` diện tích + `0.1` đồng thuận A/B), gán `severity` (`low`/`medium`/`high`) và mã `ALT-...`.
7. **Pipeline 1 lệnh & Bộ kiểm thử tự động (`cli.py`, `runner.py`, `storage.py`, `tests/`)**:
   - Giao dịch ghi kết quả an toàn (nếu lần chạy mới lỗi sẽ giữ nguyên kết quả cũ) và chế độ `agriscan demo` tạo nhanh dữ liệu mẫu đầy đủ cho Nhóm C test.

### 1.2. Các tính năng bổ sung đã hoàn thành
- Hiệu chỉnh phản xạ bằng tấm chuẩn `MAPIR T4P-R25` (ELM 2–4 ô & 1-point), kiểm tra chất lượng bão hòa/lệch sáng trước–sau (`M2.3`, `M2.5`) và kiểm chứng Mốc G1 (`< 5%`).
- Phương pháp C — phát hiện dị thường theo thời gian (`M5.3`) giữa 2 đợt khảo sát cùng `plot_id` (`agriscan compare-surveys`).
- Bổ sung chỉ số **GNDVI**, **SAVI** (`M4.2`) và thanh chú giải màu (colorbar/legend) trên `ndvi_preview.png` (`M4.6`).
- Đọc `gcp/gcp_points.csv` xuất `gcp_list.txt` cho ODM (`M3.3`) và tùy chọn bật/tắt ODM bằng `mosaicking.enabled` / `--no-mosaic`.
- Tương thích khóa file `msvcrt` để chạy trực tiếp toàn bộ CLI trên Windows PowerShell.

---

## 2. Gói dữ liệu Nhóm B bàn giao cho Nhóm C

Sau khi chạy xong 1 đợt khảo sát, Nhóm B bàn giao **1 thư mục kết quả duy nhất** (`processing/output/<ten-khao-sat>/`, lưu trên Drive/Storage dùng chung, **không commit lên Git**):

```text
<ten-khao-sat>/
├── manifest.json                 # Danh mục tổng & đường dẫn tương đối tới mọi tệp sản phẩm
├── summary.json                  # Báo cáo xử lý (trạng thái, số ảnh, số ô lưới, tổng cảnh báo)
├── workflow.yaml                 # Cấu hình thực chạy để đảm bảo khả năng tái lập
├── maps/
│   ├── orthomosaic.tif           # GeoTIFF 3 băng (red, green, nir), float32, nodata=-9999.0, UTM
│   ├── ndvi.tif                  # GeoTIFF 1 băng NDVI [-1, 1], float32, nodata=-9999.0, UTM
│   ├── vegetation_mask.tif       # GeoTIFF mặt nạ thực vật (uint8: 1=cây, 0=khác, nodata=255)
│   ├── shadow_mask.tif           # GeoTIFF mặt nạ bóng râm (uint8: 0/1, nodata=255)
│   ├── bare_soil_mask.tif        # GeoTIFF mặt nạ đất trống (uint8: 0/1, nodata=255)
│   ├── grid_id.tif               # GeoTIFF mã ô lưới (uint32, nodata=0)
│   ├── grid.geojson              # Danh sách ô phân tích (Polygon WGS84 EPSG:4326)
│   ├── statistics.json           # Thống kê chỉ số theo từng ô (khớp bảng index_values)
│   ├── statistics.csv            # Bảng thống kê dạng CSV
│   └── ndvi_preview.png          # Ảnh màu xem nhanh NDVI (chỉ dùng xem trước)
└── alerts/
    ├── alerts.geojson            # Danh sách cảnh báo + Polygon WGS84 EPSG:4326 (khớp bảng alerts)
    ├── alerts.csv                # Bảng cảnh báo dạng CSV
    └── anomaly_report.json       # Báo cáo chi tiết quá trình phát hiện bất thường
```

### Quy ước ánh xạ Schema sang Database của Nhóm C (PostgreSQL + PostGIS)
> **Nguyên tắc**: Nhóm B xuất mã dạng chuỗi (`survey_id`, `plot_id`, `unit_code`). Backend Nhóm C ánh xạ các mã chuỗi này sang khóa chính `UUID` trong Database. Toàn bộ GeoJSON đều dùng hệ tọa độ **WGS84 (`EPSG:4326`)**.

| File từ Nhóm B | Bảng DB Nhóm C | Các trường chính cần đọc |
| :--- | :--- | :--- |
| `manifest.json` (`platform_survey`) & `summary.json` | `surveys` | `survey_code`, `processing_status` (`"COMPLETED"`), đường dẫn lưu trên server của `orthomosaic.tif`, `ndvi.tif`, `summary.json`. |
| `maps/grid.geojson` | `analysis_units` | `properties.unit_code` (unique theo `plot_id`), `geometry` (`POLYGON, 4326`), `properties.center_point` (`POINT, 4326`), `properties.area_m2`. |
| `maps/statistics.json` (`records[]`) | `index_values` | `survey_id`, `unit_code`, `index_name` (`"NDVI"`), `mean_value`, `median_value`, `std_value`, `min_value`, `max_value`, `pixel_count`. |
| `alerts/alerts.geojson` (`features[]`) | `alerts` | `alert_code`, `survey_id`, `unit_code`, `anomaly_type` (`absolute`/`spatial`/`temporal`), `index_name`, `observed_value`, `reference_value`, `severity` (`low`/`medium`/`high`), `priority_score`, `status` (`"PENDING"`), `reason`, `geometry` (`POLYGON/MULTIPOLYGON, 4326`). |

---

## 3. Hướng dẫn Nhóm C sử dụng dữ liệu bàn giao

### 3.1. Cách tạo ngay 1 bộ dữ liệu mẫu để phát triển Backend & Frontend
Nếu chưa nhận gói ảnh thật, Nhóm C có thể tự sinh bộ kết quả mẫu hoàn chỉnh trong 3 giây:
```powershell
cd processing
.\.venv\Scripts\Activate.ps1
python -m agriscan.cli demo --output output/demo-for-group-c
```
Toàn bộ file mẫu hợp lệ sẽ nằm trong `processing/output/demo-for-group-c/`. *(Khi hiển thị dữ liệu demo này trên Web, cần gắn nhãn `DEMO/MOCK`).*

### 3.2. Hướng dẫn tích hợp vào Backend (Spring Boot + PostGIS)
1. **Xây dựng endpoint tiếp nhận kết quả**:
   ```http
   POST /api/surveys/{id}/processing-results
   Content-Type: multipart/form-data
   ```
   Các part nhận vào: `orthomosaic` (`orthomosaic.tif`), `ndvi` (`ndvi.tif`), `vegetationMask` (`vegetation_mask.tif`), `grid` (`grid.geojson`), `statistics` (`statistics.json`), `alerts` (`alerts.geojson`), `processingReport` (`summary.json`).
2. **Lưu trữ file phía server (bảo mật)**:
   - Tuyệt đối không nhận đường dẫn ổ đĩa máy client. Backend tự tạo đường dẫn lưu các file GeoTIFF lớn trong `AgriScan-Storage/plots/<plot_id>/surveys/<survey_id>/` và chỉ lưu đường dẫn tương đối vào bảng `surveys`.
3. **Import dữ liệu vào PostGIS theo thứ tự**:
   - **Bước 1**: Parse `maps/grid.geojson` → upsert vào bảng `analysis_units` (theo khóa duy nhất `(plot_id, unit_code)`).
   - **Bước 2**: Parse `maps/statistics.json` → lưu mảng `records` vào bảng `index_values` (chú ý các ô toàn đất trống có thể có `mean_value = null`, cần cho phép nullable).
   - **Bước 3**: Parse `alerts/alerts.geojson` → lưu từng `Feature` vào bảng `alerts` với `status = "PENDING"` và lưu `geometry` bằng `GeoJsonMapper` (SRID `4326`).
   - **Bước 4**: Cập nhật `surveys.processing_status = "COMPLETED"`.

### 3.3. Hướng dẫn hiển thị trên Frontend (ReactJS + Leaflet / MapLibre)
1. **Lớp bản đồ Raster (`orthomosaic.tif`, `ndvi.tif`, `vegetation_mask.tif`)**:
   - Không tải trực tiếp toàn bộ file GeoTIFF nặng lên trình duyệt. Dùng raster tile service hoặc chuyển sang ảnh phủ/tile phục vụ qua URL tĩnh từ Backend; dùng `maps/ndvi_preview.png` để xem nhanh.
2. **Lớp bản đồ Vector (`alerts.geojson` & `grid.geojson`)**:
   - Vẽ trực tiếp các Polygon từ API trả về (đã ở chuẩn `EPSG:4326`).
   - Tô màu cảnh báo theo `severity`: `high` (đỏ), `medium` (cam/vàng), `low` (xanh dương nhạt).
3. **Bảng cảnh báo & Luồng kiểm tra thực địa (`FieldCheck`)**:
   - Sắp xếp mặc định theo `priority_score` giảm dần (`priority_rank` tăng dần).
   - Bấm vào 1 dòng cảnh báo → bản đồ `fitBounds` nhảy tới đúng Polygon của cảnh báo đó và hiện `reason`, `observed_value`, `reference_value`.
   - **Lưu ý hiển thị**: Hiển thị đúng thông điệp **sàng lọc vùng cần kiểm tra**, không ghi là chẩn đoán bệnh; mở form `FieldCheck` để chuyên gia ghi nhận kết luận thực địa (`NORMAL`, `WATER_STRESS`, `NUTRIENT_STRESS`, `PEST_OR_DISEASE_SUSPECTED`, `OTHER`).

---

## 4. Checklist nghiệm thu bàn giao B → C

- [ ] `summary.json` có `"status": "completed"` và toàn bộ đường dẫn trong `manifest.json` tồn tại thực tế.
- [ ] `maps/orthomosaic.tif` và `maps/ndvi.tif` đọc được bình thường, đủ CRS (UTM), `transform`, `float32`, `NoData = -9999.0`.
- [ ] `maps/grid.geojson` và `alerts/alerts.geojson` hợp lệ chuẩn `EPSG:4326`, không có `geometry` rỗng hoặc `NaN`.
- [ ] Backend Nhóm C import thành công không lỗi và khớp 100% số lượng `analysis_units`, `index_values`, `alerts`.
- [ ] Mở đối chiếu vị trí `ndvi.tif` và `alerts.geojson` giữa **QGIS** và **Web bản đồ Nhóm C** khớp đúng tọa độ.

---

## 6. Gói dữ liệu khảo sát thật đã chạy sẵn bàn giao Nhóm C (Cập nhật 20/12/2026)

Nhóm B đã viết script tự động `processing/scripts/export_handover_nhomc.py` để chuyển Orthomosaic thật ghép từ OpenDroneMap (Lab 5) qua pipeline `agriscan.pipeline.runner.analyze_existing` và sinh đủ **100% file theo API `POST /api/surveys/{surveyId}/processing-results`** của Nhóm C:
- `maps/orthomosaic.tif` (`orthomosaic`) + **`maps/ortho_preview.png`** (`orthoPreview` — RGBA nền trong suốt cho Leaflet)
- `maps/ndvi.tif` (`ndvi`) + `maps/ndvi_preview.png` (`ndviPreview`) + `maps/vegetation_mask.tif` (`vegetationMask`)
- `maps/grid.geojson` (`grid`, `EPSG:4326`) + `maps/statistics.json` & `.csv` (`statistics`)
- `alerts/alerts.geojson` (`alerts`, `EPSG:4326`) + `alerts/alerts.csv`
- **`plot_boundary.geojson`** (`EPSG:4326` Polygon để tạo vùng trồng `POST /api/plots`)
- `summary.json` (`processingReport`, `synthetic: false`) + `manifest.json` (kèm `wgs84_bounds`)

| Gói bàn giao cục bộ (`processing/output/`) | Mã khảo sát (`survey_id`) | Mã vùng (`plot_id`) | Đối tượng & ngày chụp | Ô lưới | Cảnh báo |
|---|---|---|---|---:|---:|
| `handover_nhomc_bo2_lagai/` | `survey_2026-12-18_lagai_bo2` | `plot-lagai-01` | **Cây lá gai** — Đợt 1 (`18/12`, `RGN`) | `660` | `0` |
| `handover_nhomc_bo3_lagai/` | `survey_2026-12-19_lagai_bo3` | `plot-lagai-01` | **Cây lá gai** — Đợt 2 (`19/12`, `RGN`, cùng Plot với Bộ 2 để test thanh trượt thời gian & so sánh 2 đợt) | `270` | `0` |
| `handover_nhomc_bo4_saidat/` | `survey_2026-12-19_saidat_bo4` | `plot-saidat-01` | **Cây sài đất** (`19/12`, `RGN`, `50/50` ảnh ODM, `0%` cháy sáng) | `110` | `1` |

**Lệnh tái tạo lại gói bàn giao cho Nhóm C:**
```powershell
cd processing
.venv\Scripts\python.exe scripts/export_handover_nhomc.py `
  --odm-ortho ..\BaiLab\Lab5\outputs4\odm\no_gcp\odm_orthophoto\odm_orthophoto.tif `
  --survey-id survey_2026-12-19_saidat_bo4 `
  --plot-id plot-saidat-01 `
  --plot-name "Vườn cây sài đất (ngoài trời nắng)" `
  --crop-type "Cây sài đất" `
  --output output/handover_nhomc_bo4_saidat
```

*(Lưu ý: Do `processing/output/` chứa ảnh GeoTIFF nặng nên nằm trong `.gitignore`; Nhóm B nén 3 thư mục `handover_nhomc_bo2_lagai/`, `handover_nhomc_bo3_lagai/` và `handover_nhomc_bo4_saidat/` gửi qua Google Drive cho Nhóm C import trực tiếp vào Backend/Web.)*
