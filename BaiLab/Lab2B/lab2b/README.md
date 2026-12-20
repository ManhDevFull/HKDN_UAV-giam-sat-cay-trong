# Lab 2B — Chuẩn hóa tương đối bằng tấm tham chiếu tự chế (MAPIR Survey3W RGN)

Pipeline Python thực hiện bài **Lab 2B** theo Phương án B (`06-Bai-lab-thuc-hanh.md` và 2 kế hoạch khắc phục Tuần 07).

---

## 1. Cài đặt môi trường

- **Python:** `>= 3.10` (đã kiểm thử trên Python `3.14`).
- **Cài thư viện:**
  ```powershell
  pip install -r requirements.txt
  ```

---

## 2. Nơi lưu dữ liệu đầu vào & kết quả đầu ra

| Hạng mục | Đường dẫn (tính từ `BaiLab/Lab2B/`) | Ghi chú |
|---|---|---|
| **Ảnh & metadata Lần 1 (cũ)** | `lab2b/data/Lan1/` (`session_morning`, `session_noon`, `session_afternoon`, `metadata/`) | Bộ ảnh cũ `17/11/2026` (`1/125 s`, ISO 100 — giữ nguyên đối chiếu) |
| **Ảnh & metadata Lần 2 (mới)** | `lab2b/data/Lan2/` (`session_morning`, `session_noon`, `session_afternoon`, `metadata/`) | Bộ ảnh mới `18/12/2026` (`1/90 s`, ISO 100, 11 cặp RAW+JPG: 9 scene + 2 dark S1/S3) |
| **Cấu hình camera & ROI** | `lab2b/config/` (`camera.yaml`, `channels.yaml`, `rois.yaml`, `rois_lan2.yaml`) | `rois.yaml` cho Lần 1; `rois_lan2.yaml` cho Lần 2 |
| **Báo cáo Excel & biểu đồ Lần 1 (cũ)** | `Lab02B_Template.xlsx` và `lab2b/outputs/` (`charts/`, `tables/`, `qc/`) | **Giữ nguyên** bản cũ không ghi đè |
| **Báo cáo Excel Lần 2 (mới)** | `Lab02B_Lan2_Bao_cao.xlsx` (9 sheet: `00`–`07` + `08_So_sanh_Shutter`) | Báo cáo đầy đủ của đợt chụp lại `18/12/2026` |
| **Bảng số liệu, QC & biểu đồ Lần 2** | `lab2b/outputs/Lan2/` (`charts/`, `tables/`, `qc/`, `logs/`) | Gồm 3 biểu đồ `.png`, `roi_*.png`, `session_metrics.csv`, `ndvi.csv`, `shutter_comparison.csv`, `qc_report.json` |

---

## 3. Hướng dẫn chạy nhanh

Mở PowerShell tại thư mục `BaiLab\Lab2B\lab2b`:

```powershell
$env:PYTHONPATH = "src"
$env:PYTHONIOENCODING = "utf-8"

# 1. Kiểm tra phơi sáng RAW trước khi chụp chính thức (tấm trắng < 80% của 3947 DN = 3157.6 DN)
python -m lab2b.cli check-exposure data/Lan2/session_morning --roi 1300 750 2150 1400

# 2. Chạy toàn bộ pipeline cho Lần 2 -> xuất outputs/Lan2/ và ../Lab02B_Lan2_Bao_cao.xlsx
python -m lab2b.cli --root . --run Lan2 run-all

# 3. (Tùy chọn) Chạy lại từng bước lẻ cho Lần 2
python -m lab2b.cli --root . --run Lan2 validate
python -m lab2b.cli --root . --run Lan2 extract-roi
python -m lab2b.cli --root . --run Lan2 normalize
python -m lab2b.cli --root . --run Lan2 ndvi
python -m lab2b.cli --root . --run Lan2 evaluate
python -m lab2b.cli --root . --run Lan2 report

# 4. Chạy lại Lần 1 (nếu cần đối chiếu)
python -m lab2b.cli --root . --run Lan1 run-all

# 5. Chạy bộ unit test
python -m unittest discover -s tests -v
```

---

## 4. Tóm tắt bộ dữ liệu Lần 2 (`18/12/2026`, `1/90 s`, `ISO 100`)

- **Thời tiết thực tế từng phiên:** Sáng `Nắng nhẹ, 27 °C` (`09:39`); Trưa `Nắng nhẹ, có mây, 24 °C` (`10:33`); Chiều `Nắng vừa, 29 °C` (`15:14`).
- **Tấm tham chiếu tự chế (Phương án B):**
  - Tấm trắng (`REF_WHITE_01`): Bìa foam (formex) trắng mặt giấy mờ, dày `4 mm`, `37 × 37 cm` (dùng tạm; ưu tiên nâng cấp PTFE trắng mờ `≥ 3 mm`).
  - Tấm xám (`REF_GRAY_01`): Giấy cứng mờ khổ A4 (`21 × 29,7 cm`), màu xám `#808080`.
- **Phơi sáng:** `0%` bão hòa và `0%` vượt ngưỡng `80%` trên cả 3 phiên (khắc phục hoàn toàn lỗi cháy sáng của Lần 1).
