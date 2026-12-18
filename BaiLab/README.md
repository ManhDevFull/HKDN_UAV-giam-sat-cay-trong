# Thực nghiệm và kiểm tra dữ liệu

Chạy từ gốc repo với Python 3.10+ trong môi trường ảo. Giữ RAW và JPG gốc ngoài Git. Xem [SOP](../sop_thu_thap_du_lieu.md).

```bash
python -m pip install -e './processing[dev]' -r BaiLab/Lab1/script/requirements.txt -r BaiLab/Lab2B/lab2b/requirements.txt -r BaiLab/Lab3/requirements.txt -r BaiLab/Lab4/scripts/requirements.txt
```

## Trước khi chụp chính thức

Chọn vùng phẳng trong tấm trắng, tránh lá, bóng và mép tấm. Tọa độ dưới đây chỉ dùng cho 10 ảnh cảnh trong assets ngày 24–27/11. Đo lại nếu góc chụp thay đổi.

```bash
python -m agriscan.calibration.panel assets/raw/2026_1124_132746_013.RAW --roi 1650 2770 350 170 --csv reports/thu-phoi-sang.csv
```

Tạo thư mục đích trước. Truyền nhiều RAW cùng ROI bằng cách liệt kê đường dẫn. CSV mới ghi P99, số mẫu, số và tỷ lệ 0–1 theo kênh. Mã thoát 1 nếu có lỗi hoặc ROI không đạt. Với RAW Survey3W RGN 12 bit, mức mã hóa tối đa 4095 DN cho ngưỡng ≥3276 DN. Chỉ số saturated đếm mẫu chạm mức bão hòa đã cấu hình, mặc định là trần mã hóa. Cảm biến có thể bị cắt sớm hơn. Chỉ dùng `--max-dn` và `--saturation-dn` khi có căn cứ cho máy và phiên. Mức quan sát 3947 DN và ngưỡng quy ước 3940 của Lab 3 không mặc nhiên đúng cho máy khác.

## Nhập thẻ và tạo metadata

```bash
python acquisition/data-importer/src/import_sd.py --source /media/SD/DCIM --dest data/phien --survey-id phien --keep-original-names
python acquisition/metadata-tool/src/main.py --output data/phien/metadata.json --dark calibration/dark.RAW --white-roi 1650 2770 350 170
```

Dùng thư mục đích mới. Kiểm tra SHA-256, bản trùng và cặp thiếu trong logs. Tên dark, target_before, target_after được phân vào calibration. Với tên khác, chỉ định đường dẫn đúng trong metadata. Kiểm tra image_exif, giờ máy, GPS, ISO, màn trập, ngày bắt đầu và kết thúc theo nhật ký. Điền gsd_cm đo được khi cần bản đồ đơn ảnh.

## Phương án B trong process

Một thư mục cho mỗi phiên. Đặt ảnh cảnh trong raw và ảnh hiệu chỉnh ngoài raw, mỗi RAW có JPG tương ứng. Ví dụ phần calibration_target trong metadata.json của Survey3W RGN

```json
{
  "calibration_target": {
    "dark": "calibration/dark.RAW",
    "before": "calibration/target_before.RAW",
    "after": null,
    "white_roi": [1650, 2770, 350, 170]
  }
}
```

ROI theo x, y, rộng, cao trên RAW gốc. Có thể dùng before_roi và after_roi riêng. Nếu có tấm cuối phiên, khai báo after để lấy trung bình hai hệ số nhân. max_dn và saturation_dn tùy chọn như trên. Xác nhận cùng máy, nhiệt độ, ánh sáng và phiên trong nhật ký. EXIF chỉ kiểm tra được model, ngày, ISO và tốc độ tương ứng. Ảnh tối phải cùng thiết lập và đậy nắp kín.

```bash
agriscan process --input data/phien --output output/phien --experimental
```

Trừ trung bình ảnh tối từng vị trí Bayer, khử tối góc, chuẩn hóa phơi sáng cả ảnh vật và tấm rồi chia từng kênh cho trung bình ROI tấm đã xử lý. Ghép hai kênh xanh sau chuẩn hóa. Không áp hệ số phản xạ danh định của T4P-R25. Xem reference_qc trong preprocessing.json hoặc lý do trong tệp .failure.json cạnh đầu ra. Giữ relative_signal và cấm so sánh liên phiên chưa kiểm chứng. ODM cần Docker và ảnh có GPS chồng lấn. Thêm --no-mosaic để kiểm tra khung đầu tiên có GPS và GSD, vị trí chỉ xấp xỉ.

## Chạy lại các Lab

```bash
python BaiLab/Lab1/script/src/lab1_analyze.py --project BaiLab/Lab1
PYTHONPATH=BaiLab/Lab2B/lab2b/src python -m lab2b.cli --run Lan1 run-all --strict
python BaiLab/Lab3/scripts/run_lab3.py --config BaiLab/Lab3/config/lab3_config.json
python BaiLab/Lab4/scripts/roi_picker.py --raw-dir data/lab4/raw --dark-dir data/lab4/dark --out-dir output/lab4
python BaiLab/Lab4/scripts/extract_roi_measurements.py --raw-dir data/lab4/raw --dark-dir data/lab4/dark --out-dir output/lab4 --save-overlays
python BaiLab/Lab4/scripts/analyze_lab4.py --input output/lab4/roi_measurements.csv --output output/lab4
```

Lab 1 dùng data/Lan1/{single_shots,intervalometer} dưới thư mục dự án Lab 1. Lab 2B dùng lab2b/data/Lan1 và ROI trong config. Lab 3 cần toàn bộ tệp trong cấu hình, đặt tại Anh_lab3. Đối chiếu ảnh tối ngày 17/11 với nhật ký trước khi chạy. Lab 4 cần gán cụm ROI cho từng ảnh, xác nhận đủ hai nhóm, dark từng phiên, thiết lập và điều kiện chiếu sáng so sánh được trước lệnh cuối. Kiểm tra qc_by_capture.csv và ảnh overlay trước khi tổng hợp. Không dùng riêng các dòng đầy đủ để che phiên lỗi.

## M2.6 thử nghiệm trên lab3_08

```bash
python BaiLab/Lab3/scripts/m26.py BaiLab/Lab3/Anh_lab3 --dark-jpg /duong/dan/anh-toi.JPG
```

Cần 2026_1117_105740_lab3_08.RAW, 2026_1117_105741_lab3_08.JPG, 2026_1117_023312_009_dark.RAW và JPG đúng của ảnh tối. Chưa có ma trận thì chỉ xuất before. Chỉ thêm `--calibration /duong/dan/calibration.yaml` khi có ma trận hiệu chỉnh 3×3 phù hợp tín hiệu DN đã trừ tối. Mục calibration.crosstalk phải có filter RGN, order [red, green, nir], source ghi nguồn đo và matrix gồm ba hàng. Ma trận nhân bên trái vector cột của cả tấm và vật trước phép chia. So sánh NDVI tính từ trung bình ROI, có thể khác trung bình NDVI từng pixel của workbook.

[MAPIR mô tả thứ tự kênh Survey3](https://www.mapir.camera/pages/how-to-choose-a-survey3-camera-model). Giả thuyết Red đo chứa một phần NIR có thể giải thích dải NDVI hẹp. Không thể xác định hệ số từ lá và tấm foam chưa đo phổ. Cần hệ số đúng máy hoặc đo đáp ứng bằng nguồn phổ độc lập. Không tối ưu theo khoảng cách NDVI mong muốn.
