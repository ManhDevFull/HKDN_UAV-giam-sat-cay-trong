# SOP Thu Thập Dữ Liệu Ảnh Đa Phổ (Nhóm A)

## 1. Mục đích & Phạm vi
Quy trình này chuẩn hóa các bước thu thập, đặt tên, lưu trữ và kiểm tra chất lượng (QC) ảnh thực địa cho dự án UAV giám sát cây trồng, đảm bảo dữ liệu đầu vào đồng nhất khi trích xuất ROI và tính chỉ số thực vật (NDVI/GNDVI).

## 2. Thiết bị & Vật tư
- **Camera:** Survey3W RGN (cảm biến 12-bit, độ phân giải `4000 x 3000`, CFA `RGGB`: Red=`R`, Green=`G`, NIR=`B`).
- **Tấm chuẩn trắng (White Target):** Bề mặt mờ/nhám để hạn chế phản xạ gương *(nhóm đang dùng bìa foam trắng)*.
- **Phụ kiện:** Thẻ nhớ đủ dung lượng, pin dự phòng, nắp che ống kính (hoặc túi tối để chụp dark frame), giá đỡ/tripod cố định góc chụp.

## 3. Quy ước dữ liệu
- **1 lần chụp hợp lệ = 1 cặp file `RAW + JPG`**.
- Không đổi tên file gốc từ camera; lưu giữ nguyên metadata EXIF (thời gian chụp, `exposure_s`, ...).
- Cấu trúc thư mục chuẩn bên ngoài repo code:
  - `raw/` — chứa các cặp ảnh `RAW + JPG` chụp thực địa.
  - `dark/` — chứa các file dark frame tương ứng.
  - `logs/` — chứa output QC (`qc_by_capture.csv`, `qc_summary.md`), `roi_measurements.csv`, biểu đồ và ảnh overlay.

## 4. Quy trình chụp thực địa

### Bước 1: Trước khi chụp
1. Vệ sinh ống kính camera và kiểm tra bề mặt tấm trắng (sạch, phẳng, không bám bụi hoặc bóng nước).
2. Kiểm tra chế độ lưu ảnh đảm bảo xuất đồng thời **RAW + JPG**.
3. Cố định vị trí/góc máy nhất quán giữa các ngày chụp để hạn chế lệch khung ROI (`cluster_01`).

### Bước 2: Bố trí tấm trắng & đối tượng
1. Đặt tấm trắng nằm phẳng trong khung hình, cùng điều kiện ánh sáng với 2 nhóm cây (`group_ngung_tuoi` và `group_doi_chung`).
2. Tránh để bóng người, bóng lá hoặc bóng giá đỡ đổ lên tấm trắng và vùng ROI của cây.
3. Nên chụp vào khung giờ ánh sáng ổn định; tránh chụp lúc mây che/mở đột ngột liên tục.

**Kiểm tra bắt buộc trước phiên chính thức**

- Chỉnh đồng hồ giờ Việt Nam UTC+7 rồi giữ cố định. Thử dưới nắng mạnh nhất với ISO 100 và một dải tốc độ như 1/500, 1/1000, 1/2000 s. Ghi lại thông số và ánh sáng thực tế.
- [Kiểm tra ROI tấm trắng](BaiLab/README.md) trên RAW. Chọn thiết lập giữ DN dưới 80% ở cả ba kênh. Nếu chưa đạt, thử lại trước khi chụp chính thức.
- Giữ một thiết lập cho cả ba phiên Lab 2B. Mỗi phiên chụp riêng ảnh đậy nắp và ảnh tấm tham chiếu kèm JPG. Nếu phải đổi phơi sáng Lab 4, ghi ngày, lý do và tách chuỗi để đánh giá lại.

### Bước 3: Chụp ảnh thực địa
1. Thực hiện chụp theo đúng kế hoạch ngày (tránh để trống ngày giữa đợt đo).
2. Sau mỗi lần chụp, kiểm tra nhanh xem camera đã lưu đủ cả file `.RAW` và `.JPG`.

### Bước 4: Chụp Dark Frame
1. Đậy kín hoàn toàn ống kính camera (không để lọt sáng).
2. Chụp dark frame với cùng thiết lập phơi sáng/nhiệt độ tương ứng với phiên chụp để trừ nhiễu nền khi xử lý ảnh RAW.

## 5. Kiểm tra chất lượng (QC) sau khi chép dữ liệu
1. Chạy script trích xuất ROI & QC:
   ```powershell
   python BaiLab/Lab4/scripts/extract_roi_measurements.py `
     --raw-dir ..\AgriScan-Data\lab-04\raw `
     --dark-dir ..\AgriScan-Data\lab-04\dark `
     --out-dir ..\AgriScan-Data\lab-04\logs `
     --default-cluster cluster_01 `
     --save-overlays