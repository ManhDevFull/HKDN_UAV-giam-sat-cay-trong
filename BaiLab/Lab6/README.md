# Lab 6 — Phát hiện bất thường tương đối & Kiểm chứng thực địa (AgriScan)

Pipeline Python thực hiện **Lab 6** trên **3 bộ Orthomosaic thật từ Lab 5** (**Bộ 2 — Cây lá gai**, **Bộ 3 — Cây lá gai chụp lại**, **Bộ 4 — Cây sài đất**), giữ đúng định khung **sàng lọc bằng tín hiệu tương đối (`relative_signal`), không chẩn đoán bệnh cây**.

---

## 1. Cài đặt môi trường

```powershell
pip install -r requirements.txt
```

---

## 2. Kết quả 3 bộ khảo sát Lab 6

| Bộ ảnh | Đối tượng & ánh sáng | Cấu hình | Ô cảnh báo / hợp lệ | Giảm công kiểm tra | Kiểm tra tại hiện trường (TP / FP / FN / TN) | Recall / FPR |
|---|---|---|---:|---:|---|---:|
| **Bộ 2** | Cây lá gai (dưới tán cây lớn) | `config/lab6_bo2_config.json` | 20 / 69 | **71,0%** | 8 / 12 / 1 / 7 (`28/28`) | **88,9%** / 63,2% |
| **Bộ 3** | Cây lá gai chụp lại (dưới tán cây lớn) | `config/lab6_bo3_config.json` | 10 / 41 | **75,6%** | 3 / 7 / 1 / 7 (`18/18`) | **75,0%** / 50,0% |
| **Bộ 4** | Cây sài đất (ngoài trời nắng) | `config/lab6_bo4_config.json` | 5 / 35 | **85,7%** | 3 / 2 / 1 / 7 (`13/13`) | **75,0%** / **22,2%** |

Đầu ra của từng bộ nằm tại `outputs/bo{2,3,4}/`:
- `alerts/anomaly_map.png`, `screening_alerts.csv`, `non_alert_sample.csv`, `detection_summary.json`, `evaluation_summary.json`.
- `reports/Bao_cao_so_lieu_Lab6.xlsx` (5 sheet) và `reports/Bao_cao_Lab6_Phat_hien_bat_thuong.docx`.

---

## 3. Hướng dẫn chạy nhanh

Mở PowerShell tại `BaiLab\Lab6` (thay `lab6_bo4_config.json` bằng `lab6_bo2_config.json` hoặc `lab6_bo3_config.json`):

```powershell
$env:PYTHONPATH = "src"
$env:PYTHONIOENCODING = "utf-8"

# Chạy trọn gói: detect -> evaluate -> report
python -m lab6.cli --config config/lab6_bo4_config.json run-all

# Chạy bộ kiểm thử tự động (3 unit tests)
python -m unittest discover -s tests -v
```
