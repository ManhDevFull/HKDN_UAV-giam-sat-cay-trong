# Lab 5 — Mini-survey, Chuẩn hóa Phương án B & Ghép Orthomosaic (MAPIR Survey3W RGN)

Pipeline Python thực hiện bài **Lab 5** theo `06-Bai-lab-thuc-hanh.md` và 2 kế hoạch khắc phục Tuần 07.
*(Đã loại bỏ Bộ ảnh 1 do chỉ chụp cỏ thử nghiệm.)*

---

## 1. Cài đặt môi trường

- **Python:** `>= 3.10` (đã kiểm thử trên Python `3.14`).
- **Cài thư viện:**
  ```powershell
  pip install -r requirements.txt
  ```

---

## 2. Danh sách 3 bộ ảnh thực địa (Bộ 2, Bộ 3, Bộ 4)

| Bộ ảnh | Đối tượng & điều kiện chụp | Thư mục đầu vào | File cấu hình | Kết quả đầu ra | Kết quả ghép ODM (`No_GCP`) |
|---|---|---|---|---|---|
| **Bộ 2** | **Cây lá gai** — chụp dưới tán của cây lớn (bóng râm), `1/30 s`, ISO 100, `1,5 m`, `29 °C` | `data2/` (13 ảnh) | `config/lab5_lan2_config.json` | `outputs2/` | 2/13 ảnh (15,38%; With_GCP: 6/13 = 46,15%) — **Chưa đạt** `< 90%` |
| **Bộ 3** | **Chụp lại cây lá gai** dưới tán của cây lớn (do Bộ 2 chưa đạt), `1/30 s`, ISO 100, `1,5 m`, `29 °C` | `data3/` (29 ảnh) | `config/lab5_lan3_config.json` | `outputs3/` | **28/29 ảnh (96,55%)** — **Đạt** `≥ 90%` |
| **Bộ 4** | **Cây sài đất** — chụp ngoài trời nắng, `1/500 s`, ISO 100, `1,5 m`, `29 °C`, **0% cháy sáng** | `data4/` (50 ảnh) | `config/lab5_lan4_config.json` | `outputs4/` | **50/50 ảnh (100,0%)** — **Đạt** `≥ 90%` |

Mỗi thư mục `outputs{2,3,4}/` gồm:
- `qc/`: `validation.json`, `calibration_summary.json`.
- `calibrated_tiff/`: ảnh 16-bit TIFF 3 kênh (`Red 660 nm`, `Green 550 nm`, `NIR 850 nm`) đã chuẩn hóa Phương án B.
- `odm/no_gcp/` và `odm/with_gcp/`: kết quả ghép OpenDroneMap (`odm_orthophoto/odm_orthophoto.tif`, `odm_report/stats.json`, `odm_report/report.pdf`).
- `ndvi/`: bản đồ `ndvi_relative_map.png`, `ndvi_stats.json`, `screening_alerts_for_lab6.csv`.
- `reports/`: `Bao_cao_so_lieu_Lab5.xlsx` (6 sheet) và `Bao_cao_Lab5_Mini_Survey.docx`.

---

## 3. Hướng dẫn chạy nhanh

Mở PowerShell tại thư mục `BaiLab\Lab5` (thay `lab5_lan4_config.json` bằng `lab5_lan2_config.json` hoặc `lab5_lan3_config.json` tùy bộ ảnh):

```powershell
$env:PYTHONPATH = "src"
$env:PYTHONIOENCODING = "utf-8"

# 1. Tính lưới đi bộ ở độ cao thực tế 1,5 m (overlap 80/75%)
python -m lab5.cli --config config/lab5_lan4_config.json plan

# 2. Kiểm tra phơi sáng RAW (< 80% của 3947 DN = 3157.6 DN)
python -m lab5.cli --config config/lab5_lan4_config.json check-exposure data4/calibration

# 3. Chạy trọn gói: QC -> chuẩn hóa Phương án B -> tính NDVI (nếu có ortho) -> xuất báo cáo Excel & Word
python -m lab5.cli --config config/lab5_lan4_config.json run-all --ortho outputs4/odm/no_gcp/odm_orthophoto/odm_orthophoto.tif

# 4. Chạy bộ kiểm thử tự động (6 unit tests)
python -m unittest discover -s tests -v
```

---

## 4. Pipeline tự động hóa (một lệnh từ thư mục ảnh → bản đồ NDVI)

Toàn bộ dây chuyền xử lý tự động được đóng gói trong `BaiLab/Lab5/src/lab5/` (`cli.py`, `planner.py`, `raw_reader.py`, `qc.py`, `calibrate.py`, `odm_helper.py`, `ndvi_map.py`, `report.py`):

```text
Thư mục ảnh RAW+JPG (data{2,3,4}/)
  └─▶ [1] QC toàn vẹn & phơi sáng (< 80% của 3947 DN) + kiểm tra GPS
  └─▶ [2] Giải mã RAW 12-bit & chuẩn hóa Phương án B → 16-bit TIFF (Red/Green/NIR)
  └─▶ [3] Ghép Orthomosaic GeoTIFF bằng OpenDroneMap (No_GCP / With_GCP)
  └─▶ [4] Tính bản đồ NDVI tương đối (relative_signal) + danh sách sàng lọc Lab 6
  └─▶ [5] Xuất báo cáo tự động Excel (6 sheet) & Word
```

**Chạy toàn bộ dây chuyền bằng 1 lệnh (`run-all`):**

```powershell
cd BaiLab\Lab5
$env:PYTHONPATH = "src"
python -m lab5.cli --config config/lab5_lan4_config.json run-all --ortho outputs4/odm/no_gcp/odm_orthophoto/odm_orthophoto.tif
```

- Thay `config/lab5_lan4_config.json` bằng `config/lab5_lan2_config.json` (Bộ 2 — cây lá gai) hoặc `config/lab5_lan3_config.json` (Bộ 3 — chụp lại cây lá gai) để chạy cho từng bộ ảnh tương ứng.
- Nếu chưa ghép Orthomosaic, chạy `python -m lab5.cli --config config/lab5_lan4_config.json odm-cmd` để in lệnh Docker OpenDroneMap dựng sẵn rồi chạy lại lệnh `run-all --ortho ...` ở trên.
