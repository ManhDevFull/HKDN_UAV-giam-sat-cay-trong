# Hướng dẫn chạy và Báo cáo tóm tắt Lab 3 — Cây thật vs Cây giả (Phương án B)

> **Lưu ý phạm vi:** Tài liệu và bộ mã nguồn này thực hiện riêng **Lab 3** trong tài liệu [`06-Bai-lab-thuc-hanh.md`](../src/06-Bai-lab-thuc-hanh.md) theo **Phương án B** (khi nhóm chưa có tấm hiệu chỉnh chuẩn của MAPIR, sử dụng tấm tham chiếu tự chế đặt trong cùng khung hình). Toàn bộ mã nguồn, cấu hình và sản phẩm nộp bài của Lab 3 được đóng gói độc lập trong thư mục `lab3/`, tách biệt hoàn toàn với dự án chính và các bài lab khác.

---

## 1. Cấu trúc thư mục của gói nộp bài Lab 3

```text
Lab3/
├── HUONG-DAN-CHAY-LAB3.md                       # Bản sao hướng dẫn chạy nhanh ở thư mục gốc
├── src/                                         # Tài liệu hướng dẫn gốc của dự án (00 .. 06)
│   └── 00-BAT-DAU-TAI-DAY.md .. 06-Bai-lab-thuc-hanh.md
└── lab3/                                        # Thư mục độc lập của riêng bài thực hành Lab 3
    ├── README.md                                # Hướng dẫn chi tiết cách chạy Lab 3 & tóm tắt kết quả (file này)
    ├── Anh_lab3/                                # 7 cặp ảnh RAW (12-bit, 18 MB) + JPG gốc từ camera Survey3W RGN
    ├── config/
    │   └── lab3_config.json                     # Cấu hình thông số camera, mức nền tối và tọa độ ROI (có version)
    ├── scripts/
    │   ├── survey3_raw.py                       # Mô-đun giải mã RAW 12-bit packed (little-endian) & tách kênh R-G-NIR
    │   ├── analyze_lab3.py                      # Mô-đun kiểm tra cháy sáng, chuẩn hóa Phương án B, tính NDVI & vẽ hình
    │   ├── generate_reports.py                  # Mô-đun sinh file Excel (.xlsx) và Word (.docx) cùng phông Times New Roman
    │   └── run_lab3.py                          # Script chạy trọn gói (1 lệnh duy nhất sinh toàn bộ kết quả nộp bài)
    └── output/                                  # Toàn bộ kết quả đầu ra để nộp bài Lab 3
        ├── Bao_cao_Lab3_Cay_that_vs_Cay_gia.docx    # Báo cáo Word hoàn chỉnh (phông chữ Times New Roman)
        ├── Bao_cao_so_lieu_Lab3.xlsx                # Bảng số liệu Excel 4 sheet + hình minh họa (Times New Roman)
        ├── lab3_ndvi_table.csv                      # Bảng tổng hợp NDVI tương đối (UTF-8 BOM)
        ├── lab3_results.json                        # Toàn bộ số liệu chi tiết & metadata (`reference_type: "tu-che"`)
        └── figures/
            ├── fig1_so_sanh_rgb_vs_ndvi.png         # [Yêu cầu nộp 1] Ảnh so sánh RGB/JPG gốc vs Bản đồ NDVI tô màu
            ├── fig2_so_do_vung_roi_lab3_08.png      # Sơ đồ vị trí các vùng lấy mẫu (ROI) trên ảnh chuẩn lab3_08
            ├── fig3_bieu_do_ndvi_va_pho_phan_xa.png # Biểu đồ cột NDVI tương đối (TB ± SD) và phổ phản xạ 3 kênh
            └── fig4_kiem_tra_chay_sang_raw.png      # Biểu đồ histogram kiểm tra cháy sáng trên dữ liệu RAW 12-bit
```

---

## 2. Yêu cầu môi trường & Cài đặt thư viện

- **Hệ điều hành:** Windows / macOS / Linux
- **Python:** từ `3.10` trở lên (đã kiểm thử trên Python `3.14.0`)
- **Các thư viện Python cần có:** `numpy`, `Pillow`, `matplotlib`, `openpyxl`, `python-docx`

Nếu máy chưa cài đủ thư viện, mở **PowerShell** hoặc **Command Prompt** và chạy lệnh:

```powershell
pip install numpy pillow matplotlib openpyxl python-docx
```

---

## 3. Cách chạy Lab 3 để tạo ra toàn bộ kết quả

### Cách 1 — Chạy trọn gói bằng 1 lệnh duy nhất (Khuyến nghị)

Mở terminal tại thư mục gốc `D:\University\HK126\HKDN\BaiLab\Lab3` và chạy:

```powershell
python lab3/scripts/run_lab3.py
```

script sẽ đọc trực tiếp 7 file `.RAW` trong `lab3/Anh_lab3/`, thực hiện toàn bộ quy trình chuẩn hóa theo Phương án B và tự động tạo mới tất cả các file trong thư mục `lab3/output/`:
1. `lab3/output/Bao_cao_Lab3_Cay_that_vs_Cay_gia.docx` (Báo cáo Word trình bày hoàn chỉnh, đồng nhất phông **Times New Roman**).
2. `lab3/output/Bao_cao_so_lieu_Lab3.xlsx` (File Excel gồm 4 sheet chi tiết + biểu đồ nhúng sẵn, đồng nhất phông **Times New Roman**).
3. `lab3/output/figures/*.png` (4 hình minh họa độ phân giải cao 200–220 DPI).
4. `lab3/output/lab3_ndvi_table.csv` và `lab3/output/lab3_results.json`.

### Cách 2 — Chạy riêng từng bước (nếu muốn tùy chỉnh cấu hình hoặc báo cáo)

- **Bước 1 — Phân tích dữ liệu RAW, xuất JSON/CSV và vẽ 4 hình minh họa:**
  ```powershell
  python lab3/scripts/analyze_lab3.py --config lab3/config/lab3_config.json
  ```
- **Bước 2 — Tạo lại file Excel và Báo cáo Word từ kết quả JSON:**
  ```powershell
  python lab3/scripts/generate_reports.py
  ```

### Cách cập nhật khi bổ sung ảnh nền tối (đậy nắp ống kính) hoặc thay đổi ROI

Mọi tham số đều được cấu hình tập trung trong [`lab3/config/lab3_config.json`](config/lab3_config.json) (không hard-code trong mã nguồn):
- Nếu chụp bổ sung ảnh đậy nắp ống kính (ví dụ `dark_frame.RAW`), chỉ cần sửa mục `"dark"` trong `lab3_config.json`:
  ```json
  "dark": {
    "mode": "frame",
    "raw": "dark_frame.RAW",
    "values": [0, 0, 0]
  }
  ```
- Sau đó chạy lại `python lab3/scripts/run_lab3.py` để tái lập toàn bộ bảng số liệu và báo cáo.

---

## 4. Tóm tắt quy trình xử lý kỹ thuật (Phương án B)

1. **Giải mã trực tiếp file `.RAW` 12-bit của MAPIR Survey3W (RGN):**
   - Mỗi file `.RAW` có dung lượng đúng `18.000.000 byte` cho ảnh `4000 × 3000` điểm ảnh (12 bit/pixel, đóng gói 2 điểm ảnh vào 3 byte theo thứ tự little-endian: `px0 = b0 | ((b1 & 0x0F) << 8)`, `px1 = (b1 >> 4) | (b2 << 4)`).
   - Tách trực tiếp trên lưới Bayer `RGGB` về 3 kênh độ phân giải `2000 × 1500` (không nội suy demosaic để tránh trộn lẫn giá trị bức xạ giữa kênh Đỏ và kênh NIR):
     - Kênh **Red (660 nm)** tại vị trí `(0, 0)`
     - Kênh **Green (550 nm)** là trung bình hai vị trí `(0, 1)` và `(1, 0)`
     - Kênh **NIR (850 nm)** tại vị trí `(1, 1)`
2. **Sàng lọc cháy sáng (Saturation check) theo Bước 2 của Phương án B:**
   - Cảm biến đạt mức bão hòa thực tế tại `3947 DN` (kiểm tra ngưỡng cắt tại `3940 DN` và ngưỡng khuyến nghị 80% tại `3276 DN`).
   - Toàn bộ 7 ảnh chụp ngày `17/11/2026` đều khóa phơi sáng cố định (`1/125s`, `ISO 100`, `f/2.8`). Tuy nhiên, 6 ảnh chụp ngoài nắng gắt (`lab3_01` đến `lab3_07`) bị cháy sáng tấm tham chiếu hoặc nền sàn gạch trắng (`35% – 94%` điểm ảnh trên tấm tham chiếu chạm trần `3947 DN`).
   - Ảnh **`lab3_08`** (`2026_1117_105740_lab3_08.RAW`), chụp trong điều kiện bóng râm đều, có **0,00% điểm ảnh bão hòa** trên cả 3 kênh và chứa đầy đủ lá tươi, lá khô, cây nhựa, bìa xanh, túi vải xám, nền gạch và hai tấm tham chiếu tự chế, nên được dùng làm **ảnh chuẩn chính**.
   - **Kiểm tra QC mẫu Đất (`lab3_05`, `lab3_06`, `lab3_07`):** Kiểm tra tự động phát hiện ROI mẫu Đất trên `lab3_05` bị bão hòa **16,22% (Red) / 29,67% (Green)** và ROI túi vải xám trên `lab3_07` bị bão hòa **35,73% (Green)** (vượt ngưỡng cho phép 1%) → đều bị gắn cờ `REJECTED_SATURATED` và **không đưa vào bảng số liệu hợp lệ** (xem `output/lab3_roi_qc_table.csv`).
3. **Chuẩn hóa phản xạ tương đối, dark frame thật và thử nghiệm M2.6:**
   - Sử dụng **ảnh đậy nắp thật cùng ngày 17/11/2026** (`2026_1117_023312_009_dark.RAW`, cùng ISO 100, 1/125s, RGN): `DN_nền_tối = (Red: 7,72; Green: 7,68; NIR: 7,66) DN`.
   - Công thức chuẩn hóa với từng kênh $c \in \{\text{Red}, \text{Green}, \text{NIR}\}$:
     $$R_{\text{tương\_đối}}(c) = \frac{DN_{\text{vật}}(c) - DN_{\text{nền\_tối}}(c)}{DN_{\text{tấm}}(c) - DN_{\text{nền\_tối}}(c)}, \qquad NDVI_{\text{tương\_đối}} = \frac{NIR_{\text{tđ}} - Red_{\text{tđ}}}{NIR_{\text{tđ}} + Red_{\text{tđ}}}$$
   - Khảo sát thử nghiệm khử nhiễu chéo kênh **M2.6 (`experimental`)** trên `lab3_08` được xuất tại `output/lab3_m26_crosstalk_experimental.csv` và sheet `Thu_nghiem_M26_Experimental` trong Excel.

---

## 5. Bảng kết quả tổng hợp Lab 3 (Dark frame thật ~7,7 DN, chỉ giữ các ROI đạt QC trên `lab3_08`)

| STT | Vật thể thí nghiệm | Ảnh nguồn | Số pixel ROI | NDVI thô | **NDVI tương đối (TB ± SD)** | Ghi chú |
|:---:|---|:---:|---:|---:|:---:|---|
| 1 | **Lá cây tươi** | `lab3_08` | 10.275 | -0,0615 | **+0,2581 ± 0,0311** | Cao nhất bảng (còn hẹp so với túi vải xám: Δ = +0,0530) |
| 2 | **Bìa màu xanh lá** | `lab3_08` | 25.200 | -0,1150 | **+0,2072 ± 0,0163** | Nằm sát mức Vật xám ($\|\Delta\| = 0,0021$) |
| 3 | Vật xám trung tính (túi vải) | `lab3_08` | 78.750 | -0,1162 | **+0,2051 ± 0,0302** | Mốc vật xám trung tính |
| 4 | Nền gạch lát (đối chứng phụ) | `lab3_08` | 3.750 | -0,1633 | **+0,1558 ± 0,0473** | Nền vô cơ |
| 5 | **Cây nhựa giả màu xanh** | `lab3_08` | 6.175 | -0,1640 | **+0,1555 ± 0,0553** | Nằm sát Nền gạch; thấp hơn lá tươi Δ = +0,1026 |
| 6 | Tấm tham chiếu xám | `lab3_08` | 24.000 | -0,1912 | **+0,1311 ± 0,0163** | Tấm tham chiếu xám kiểm tra chéo |
| 7 | **Lá cây khô** | `lab3_08` | 11.475 | -0,1970 | **+0,1236 ± 0,0345** | Thấp hơn lá tươi Δ = +0,1345 |
| 8 | **Tấm tham chiếu trắng (tự chế)** | `lab3_08` | 37.125 | -0,3143 | **-0,0001 ± 0,0152** | Mốc chuẩn hóa ($NDVI_{\text{tđ}} = 0$) |

*(Mẫu **Đất** trên `lab3_05` bị loại do bão hòa 29,67% Green / 16,22% Red; cần bổ sung mẫu Đất vào cùng 1 khung hình không cháy sáng khi chụp lại Lab 3 với tấm PTFE và tốc độ màn trập chuẩn.)*

---

## 6. Thông tin bộ tấm tham chiếu tự chế đã sử dụng

Nguồn xác minh: [`assets/Ảnh tấm tham chiếu/Mô tả.md`](../../assets/Ảnh%20tấm%20tham%20chiếu/Mô%20tả.md):
- **Tấm tham chiếu trắng (`REF_WHITE_01`):** Bìa foam (formex) trắng mặt giấy mờ, độ dày `4 mm`, kích thước `37 × 37 cm`, cứng phẳng và không xuyên sáng *(xếp loại dùng tạm theo Phương án B; chưa kiểm chứng OBA trên mặt giấy, ưu tiên nâng cấp sang PTFE trắng mờ dày ≥ 3 mm)*.
- **Tấm tham chiếu xám (`REF_GRAY_01`):** Giấy cứng bề mặt mờ khổ A4 (`21 × 29,7 cm`), in phủ đều màu xám trung tính `#808080` *(mực in tối ưu cho RGB nên có thể khác biệt phản xạ ở vùng NIR 850 nm so với túi vải xám)*.
