# AgriScan — Nhóm B (Xử lý ảnh đa phổ & Phân tích bất thường)

## 1. Giới thiệu ngắn gọn phần Nhóm B

- **Vai trò**: Tiếp nhận dữ liệu khảo sát từ Nhóm A (`RAW + JPG + metadata.json`), thực hiện hiệu chỉnh ảnh, ghép ảnh trực giao (Orthomosaic), tính chỉ số thực vật, sàng lọc vùng bất thường và xuất dữ liệu bàn giao cho Nhóm C.
- **Thiết bị hỗ trợ**: Camera đa phổ **MAPIR Survey3W bản RGN** (`Red 660nm`, `Green 550nm`, `NIR 850nm`, định dạng RAW 12-bit packed `4000×3000`). Không tính NDRE (vì bản RGN không có kênh Red-Edge).
- **Nguyên tắc kỹ thuật**:
  - **Sàng lọc, không chẩn đoán**: Khoanh vùng cây/ô bất thường theo thống kê không giám sát (Ngưỡng tuyệt đối A, Z-score không gian B, Thời gian C) để chuyên gia đi kiểm tra thực địa.
  - **Dữ liệu gốc bất biến**: Không bao giờ sửa file trong `assets/` hoặc `raw/`; mọi sản phẩm ghi vào thư mục `output/` mới.
  - **Cấu hình hóa toàn bộ ngưỡng**: Mọi tham số đều đặt trong `configs/workflow.yaml` (không hard-code).

### Cấu trúc mã nguồn chính (`processing/`)
```text
processing/
├── configs/
│   ├── workflow.yaml          # Cấu hình toàn bộ ngưỡng & tham số pipeline
│   └── camera.yaml            # Cấu hình cảm biến MAPIR Survey3W RGN
├── src/
│   ├── agriscan/
│   │   ├── cli.py             # Giao diện dòng lệnh (agriscan)
│   │   ├── io/                # Đọc metadata, kiểm tra đầu vào, đọc RAW & GeoTIFF
│   │   ├── calibration/       # Giải mã RAW 12-bit, tách band R/G/NIR, tiền xử lý bức xạ
│   │   ├── mosaicking/        # Chạy OpenDroneMap (Docker) & kiểm định chất lượng ghép
│   │   ├── indices/           # Tính NDVI, tách nền (thực vật/đất/bóng), chia ô lưới & thống kê
│   │   ├── anomalies/         # Phát hiện bất thường A/B, gom cụm & xếp hạng ưu tiên 0–100
│   │   └── pipeline/          # Điều phối pipeline, transaction ghi kết quả, dữ liệu demo
│   └── processing/            # Thư viện lõi ghép cặp JPG/EXIF, lens profile & bức xạ Survey3W
└── tests/                     # Bộ kiểm thử tự động pytest (theo yêu cầu Tuần 14 tài liệu 04)
```

---

## 2. Cài đặt môi trường

Yêu cầu: **Python 3.10+** (Windows PowerShell hoặc Linux/WSL).

```powershell
cd processing
python -m venv .venv
.\.venv\Scripts\Activate.ps1        # Linux/WSL: source .venv/bin/activate
python -m pip install -e ".[dev]"
python check_environment.py         # Kiểm tra nhanh các thư viện GIS & xử lý ảnh
```

*(Nếu chạy ghép ảnh OpenDroneMap thực tế trên Docker, cài thêm Docker và kéo image `docker pull opendronemap/odm:3.5.6`).*

---

## 3. Hướng dẫn chạy Test

Mở PowerShell tại thư mục `processing/` và **bắt buộc kích hoạt `.venv` trước** (sau khi chạy, đầu dòng Terminal phải hiện `(.venv)`):

```powershell

cd processing

.\.venv\Scripts\Activate.ps1        # Linux/WSL: source .venv/bin/activate
```

*(Nếu chưa từng cài package vào `.venv`, chạy thêm 1 lần: `python -m pip install -e ".[dev]"`).*

### 3.1. Chạy Demo toàn trình trên dữ liệu mẫu (khuyến nghị chạy trước)
Tạo bản đồ mẫu có sẵn vùng cây khỏe, cây yếu, đất trống và bóng râm $\rightarrow$ tính NDVI, tách nền, chia ô lưới và sinh cảnh báo A/B (không cần ảnh thật hay Docker):
```powershell
python -m agriscan.cli demo --output output/demo-test
```
- **Kết quả kiểm tra**: Xuất đầy đủ `manifest.json`, `summary.json`, `maps/ndvi_preview.png`, `maps/ndvi.tif`, `maps/*_mask.tif`, `maps/grid.geojson`, `maps/statistics.csv`, `alerts/alerts.geojson`, `alerts/alerts.csv` trong `processing/output/demo-test/`.

### 3.2. Kiểm tra dữ liệu đầu vào từ Nhóm A (`validate`)
```powershell
python -m agriscan.cli validate ..\assets\survey_2026-11-02
```
- **Kết quả kiểm tra**: Trả JSON xác nhận schema `metadata.json`, đếm số file `.RAW`/`.JPG`, quét EXIF/GPS và cảnh báo nếu thiếu ảnh tấm chuẩn hoặc file hỏng.

### 3.3. Giải mã file `.RAW` 12-bit MAPIR Survey3W (`read-raw`)
```powershell
python -m agriscan.cli read-raw ..\assets\survey_2026-11-02\raw\2026_1102_041147_001.RAW --metadata ..\assets\survey_2026-11-02\metadata.json
```
- **Kết quả kiểm tra**: Giải nén mảng `4000×3000` (`uint16`), in `min/max/mean/std`, số pixel bão hòa và thông tin filter `RGN (660/550/850nm)`.

### 3.4. Tách 3 kênh phổ `red.tif`, `green.tif`, `nir.tif` (`extract-bands`)
```powershell
python -m agriscan.cli extract-bands ..\assets\survey_2026-11-02\raw\2026_1102_041147_001.RAW --metadata ..\assets\survey_2026-11-02\metadata.json --output data/intermediate/test-bands
```
- Thêm cờ `--full-res` nếu muốn nội suy từ độ phân giải mặt phẳng Bayer gốc (`1500×2000`) lên `3000×4000`.

### 3.5. Chạy Pipeline 1 lệnh trên bộ ảnh thật (`process`)

Cần [khai báo ảnh tối, tấm trắng và ROI](../BaiLab/README.md) theo Phương án B. Thiếu dữ liệu hoặc QC không đạt sẽ dừng và ghi `*.failure.json`.

```powershell
python -m agriscan.cli process --input ..\assets\survey_2026-11-02 --output output/survey-real-test --experimental
```
- Cờ `--experimental` bắt buộc khi chưa có ảnh tấm chuẩn hiệu chỉnh phản xạ tuyệt đối (chỉ sàng lọc NDVI tương đối trong cùng đợt khảo sát).
- Nếu đã có sẵn `orthomosaic.tif` 3 băng `float32` (`units=relative_signal`, `band_order=red,green,nir`):
  ```powershell
  python -m agriscan.cli analyze duong-dan/orthomosaic.tif --survey-id survey-001 --plot-id plot-A --experimental
  ```

### 3.6. Chạy bộ kiểm thử tự động (`pytest`)
```powershell
pytest tests/test_odm.py tests/test_workflow_config.py tests/test_indices.py tests/test_anomalies.py tests/test_radiometry.py -v
```
*(Trên Linux/WSL có thể chạy toàn bộ 100% thư mục: `pytest tests -q`).*
