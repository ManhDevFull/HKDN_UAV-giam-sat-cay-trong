# AgriScan — Lab 1: Làm quen thiết bị MAPIR Survey3

## 1. Môi trường & Công cụ
- **Phiên bản Python:** Python `3.14.0` (tương thích Python `3.11+` trên Windows)
- **Môi trường ảo:** `.venv/` (đã cài sẵn các thư viện trong `requirements.txt`: `numpy`, `pandas`, `Pillow`, `rawpy`, `tifffile`, `openpyxl`, `python-docx`)
- **Công cụ đọc EXIF:** `ExifTool` (phiên bản `13.64`, đã tích hợp cơ chế tự động fallback qua `Pillow` nếu chưa có trong `PATH`)

---

## 2. Cấu trúc dữ liệu đầu vào (gộp chung RAW + JPG trong từng thư mục)
- **Lần 1 (`data/Lan1/` — bộ 30 cặp ảnh chính ngày 17/11/2026):**
  - Bộ 10 ảnh vật thể (Single Shots): `data/Lan1/single_shots/` (`10 .RAW` + `10 .JPG`)
  - Bộ 20 ảnh hẹn giờ (Intervalometer): `data/Lan1/intervalometer/` (`20 .RAW` + `20 .JPG`)
- **Lần 2 (`data/Lan2/<shutter>/single_shots/` — 32 cặp ảnh thử nghiệm đa tốc độ màn trập ngày 16/12/2026, trời âm u nhiều mây 26 °C, đồng hồ đúng UTC+7):**
  - `data/Lan2/1_500s/single_shots/` (`11 cặp RAW+JPG`)
  - `data/Lan2/1_30s/single_shots/` (`11 cặp RAW+JPG`)
  - `data/Lan2/1_8s/single_shots/` (`10 cặp RAW+JPG`)

---

## 3. Cách chạy dự án

Mở **PowerShell** tại thư mục `BaiLab\Lab1\script` và thực hiện:

### Bước 1: Kích hoạt môi trường ảo `.venv` (nếu đã có thư mục .venv rồi thì không cần làm bước này)
```powershell
.\.venv\Scripts\Activate.ps1
```
*(Nếu cài mới từ đầu trên máy khác: chạy `python -m venv .venv`, kích hoạt `.venv`, sau đó chạy `pip install -r requirements.txt`)*

### Bước 2: Chạy script phân tích ảnh RAW & JPG
```powershell
python src/lab1_analyze.py --project .
```
Script sẽ tự động:
1. Giải mã toàn bộ file `.RAW` 12-bit (`3000 × 4000`, `uint16`) của camera MAPIR Survey3.
2. Tính toán và in ra màn hình kích thước ma trận, kiểu dữ liệu, dải giá trị `[min, max, mean, P01, P99]` của toàn ảnh và **từng kênh** (4 mặt phẳng Bayer 2×2 đối với `.RAW` và 3 kênh đối với `.JPG`).
3. Trích xuất thông số EXIF (`Model`, `ExposureMode`, `FNumber`, `DateTimeOriginal`, `ISO`, `ExposureTime`, tọa độ `GPSLatitude`, `GPSLongitude`, `GPSAltitude`) từ file `.JPG` tương ứng.
4. Tự động kiểm tra chất lượng (QC): tính tỷ lệ pixel `>= 80%` mức tối đa hiệu dụng (`3157,6 DN`), tỷ lệ pixel bão hòa (`>= 3940 DN`), gắn cờ cháy sáng (`OK` / `CANH_BAO_>80%` / `CHAY_SANG`) và tự động phát hiện lỗi tọa độ GPS kinh độ `≈ 0°` (`LOI_GPS_KINH_DO_0`).

### Bước 3: Cập nhật file Excel và tạo Báo cáo Word Lab 1
```powershell
python src/generate_lab1_report.py
```
Script sẽ tự động cập nhật `../Lab1.xlsx` (bổ sung cột QC GPS, QC phơi sáng, sheet `Tong_hop_QC_30_anh` theo từng kênh P99 Red/Green/NIR và sheet `Kết luận`) và sinh báo cáo Word `../Bao_cao_Lab1_Lam_quen_thiet_bi.docx` (phông Times New Roman, cỡ chữ nhỏ nhất 13 pt, giãn dòng 1.5, đánh số heading và mục lục).

*(Tùy chọn)* Để kiểm tra riêng EXIF của 1 ảnh bằng `exiftool`, luôn trỏ vào file `.JPG`:
```powershell
exiftool data/single_shots/jpg/2026_1117_lab1_cat.JPG
```

---

## 4. Xem kết quả ở đâu?

Sau khi chạy xong, toàn bộ kết quả được lưu tại:

1. **Trên màn hình Terminal & Báo cáo văn bản:**
   - `results/raw_report.txt`: Bản in chi tiết kích thước ma trận và dải giá trị từng kênh của cả 30 cặp ảnh `RAW + JPG`.
2. **Bảng dữ liệu thống kê & EXIF (CSV / JSON):**
   - `results/ket_qua_single_shots.csv`: Thống kê ma trận RAW, JPG (toàn ảnh + từng kênh) và EXIF/GPS của **10 cặp ảnh vật thể**.
   - `results/ket_qua_20_anh.csv`: Thống kê ma trận RAW, JPG (toàn ảnh + từng kênh) và EXIF/GPS của **20 cặp ảnh intervalometer**.
   - `results/exif_all.json`: Dữ liệu EXIF gốc dạng JSON xuất từ `ExifTool`.
3. **Bảng tổng hợp & Báo cáo nộp bài (ở thư mục `Lab1/`):**
   - `Lab1.xlsx`: Gồm 9 sheet (`So sánh RAW và JPG lần 1`, `EXIF_GPS lần 1`, `RAW lần 1`, `So sánh RAW và JPG lần chụp 2`, `EXIF_GPS lần chụp 2`, `RAW lần chụp 2`, `Tong_hop_QC_Tat_ca`, `So_sanh_Shutter_Lan2`, `Kết luận`).
   - `Bao_cao_Lab1_Lam_quen_thiet_bi.docx`: Báo cáo Word hoàn chỉnh định dạng Times New Roman (cỡ nhỏ nhất 13 pt, cách dòng 1.5, đánh số heading và có mục lục).
