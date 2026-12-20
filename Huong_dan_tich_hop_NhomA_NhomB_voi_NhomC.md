# HƯỚNG DẪN TÍCH HỢP & BÀN GIAO DỮ LIỆU: NHÓM A & NHÓM B → NHÓM C (AGRISCAN)

> Tài liệu này giúp **Nhóm A (Thu thập dữ liệu & Thực địa)** và **Nhóm B (Xử lý ảnh & Phân tích)** hiểu rõ cần cung cấp dữ liệu gì, định dạng nào, và cách đưa dữ liệu thật lên nền tảng Web của **Nhóm C** (Backend Spring Boot + PostgreSQL/PostGIS + Frontend React/Leaflet).
>
> **Nguyên tắc Tuần 7:** Hệ thống Frontend đã **gỡ bỏ hoàn toàn chế độ DEMO/mock fallback**. Mọi màn hình (Bản đồ, Cảnh báo, Xuất phiếu giao việc, Xác minh thực địa) đều chạy **100% trên dữ liệu thật từ Backend/PostgreSQL** — nếu API hoặc kết nối lỗi, giao diện sẽ báo lỗi trực tiếp.

---

## 1. Luồng dữ liệu tổng thể (A → B → C)

```mermaid
flowchart LR
    A["Nhóm A: Bay UAV, Metadata & Thực địa"] -->|"metadata.json + raw/ + gcp"| B["Nhóm B: Xử lý ảnh & Phân tích (ODM/NDVI/Alerts)"]
    B -->|"orthomosaic/ndvi + grid/stats/alerts + summary.json"| C["Nhóm C: Backend (PostGIS) & Web (Leaflet)"]
    C -->|"Phiếu giao việc (.xlsx / .csv / PDF)"| A
    A -->|"Form xác minh thực địa (GPS + ảnh minh chứng)"| C
```

---

## 2. Hướng dẫn cho Nhóm A (Thu thập dữ liệu & Kiểm tra thực địa)

### 2.1. Dữ liệu đầu vào cần chuẩn bị (gửi cho Nhóm B & Nhóm C)
1. **Thông tin vùng trồng (`Plot`)** — để tạo vùng trồng trên trang **Quản lý Plot**:
   - Tên vùng trồng, loại cây trồng, tên chủ vườn/đơn vị.
   - Ranh giới lô đất dạng **GeoJSON Polygon**, hệ tọa độ **WGS84 (`EPSG:4326`)** theo thứ tự `[longitude, latitude]`.
2. **Thông tin đợt bay (`Survey`)** — để tạo đợt khảo sát trên trang **Quản lý Survey**:
   - `survey_id` / `surveyCode` duy nhất (ví dụ: `SRV-20261220-01`).
   - Thời gian bắt đầu/kết thúc (chuẩn ISO 8601), người vận hành (`operator`), phương thức thu thập (`acquisitionMethod`), bộ lọc camera (`cameraFilter`).
   - *(Lưu ý: Nên giữ thống nhất `cameraFilter` giữa các đợt bay cùng Plot để dùng tính năng **So sánh 2 đợt cạnh nhau** trên bản đồ — hệ thống sẽ cảnh báo nếu 2 đợt khác filter).*
3. **Bộ ảnh & tệp chuẩn (giao cho Nhóm B):**
   - `metadata.json` đúng schema đầu vào `A → B`.
   - Thư mục `raw/` (cặp `.RAW` / `.JPG`, ảnh tấm hiệu chỉnh bức xạ nếu có, không chứa file hỏng/0-byte).
   - File `gcp/gcp_points.csv` (nếu có đo điểm khống chế mặt đất GCP để tránh lệch tọa độ khi ghép ảnh).

### 2.2. Quy trình sử dụng công cụ thực địa trên Web Nhóm C
Khi Nhóm B đã xử lý và dữ liệu đã được upload lên hệ thống:
1. **Nhận phiếu giao việc** từ trang **Danh sách cảnh báo (`/alerts`)**:
   - Quản lý tích chọn các cảnh báo cần kiểm tra → bấm **“Xuất phiếu giao việc”** → xuất **Excel (`.xlsx`)**, **CSV (`.csv`)**, hoặc **In / Lưu PDF**.
   - Phiếu gồm: Mã cảnh báo, Vùng/Đợt/Ô lưới, Tọa độ GPS `(Lat, Lon)`, chỉ số NDVI, mức độ ưu tiên và ô ghi tay kết luận.
2. **Nhập kết quả xác minh thực địa**:
   - Trên trang `/alerts`, bấm **“Xác minh”** tại đúng dòng cảnh báo (hoặc trong modal chi tiết kỹ thuật).
   - Điền **Người kiểm tra**, **Thời gian kiểm tra**, chọn **Kết luận thực địa** (khớp ràng buộc DB: `NORMAL`, `WATER_STRESS`, `NUTRIENT_STRESS`, `PEST_OR_DISEASE_SUSPECTED`, `OTHER`).
   - Bấm **“Lấy GPS hiện tại”** (hoặc kiểm tra lại tọa độ Lat/Lon điền sẵn từ tâm ô cảnh báo).
   - Ghi chú hiện trạng & đính kèm **ảnh minh chứng** (`.jpg`, `.jpeg`, `.png`, `.webp`, tối đa **10MB**).
   - Tích chọn **“Tự động chuyển trạng thái cảnh báo sang Đã xác thực (`VERIFIED`)”** → bấm **Lưu**.
3. **Tra cứu lịch sử**:
   - Xem lại toàn bộ biên bản đã lưu, lọc theo vùng trồng/đợt/kết luận và phóng to ảnh minh chứng tại trang **Xác minh thực địa (`/field-checks`)**.

---

## 3. Hướng dẫn cho Nhóm B (Xử lý ảnh & Bàn giao sản phẩm)

Xem thêm chi tiết hợp đồng kỹ thuật trong [Ban_giao_NhomB_cho_NhomC.md](file:///F:/stHKDN/Ban_giao_NhomB_cho_NhomC.md). Dưới đây là bảng đối chiếu **chính xác theo API hiện tại** của Nhóm C:

### 3.1. Endpoint upload kết quả xử lý
```http
POST /api/surveys/{surveyId}/processing-results?replace=false
Content-Type: multipart/form-data
```
*(Đặt `replace=true` nếu cần ghi đè dữ liệu thống kê/cảnh báo đã import trước đó của cùng đợt khảo sát).*

| Tên field (`multipart`) | File từ Nhóm B | Bắt buộc / Ghi chú |
| :--- | :--- | :--- |
| `orthomosaic` | `maps/orthomosaic.tif` (hoặc ảnh) | GeoTIFF gốc phục vụ lưu trữ/tải về. **Trình duyệt không render trực tiếp `.tif`.** |
| `orthoPreview` | `maps/ortho_preview.png` (`.jpg`/`.png`/`.webp`) | **Rất nên gửi kèm** để hiển thị trực tiếp lớp ảnh trực giao trên bản đồ Leaflet. |
| `ndvi` | `maps/ndvi.tif` | GeoTIFF 1 băng NDVI (`float32`, `NoData = -9999.0`). |
| `ndviPreview` | `maps/ndvi_preview.png` | Ảnh màu xem nhanh NDVI (kèm colorbar). |
| `vegetationMask` | `maps/vegetation_mask.tif` | Mặt nạ thực vật (`uint8`). |
| `grid` | `maps/grid.geojson` | **Bắt buộc chuẩn `EPSG:4326` (WGS84)**. Backend import vào bảng `analysis_units`. |
| `statistics` | `maps/statistics.json` / `.csv` / `.xlsx` | Thống kê theo `unit_code`. Backend import vào bảng `index_values`. |
| `alerts` | `alerts/alerts.geojson` | **Bắt buộc chuẩn `EPSG:4326` (WGS84)**. Backend import vào bảng `alerts` (`status = PENDING`). |
| `processingReport` | `summary.json` | Báo cáo xử lý đợt bay (metadata/trạng thái). |

### 3.2. Các lưu ý quan trọng để không lỗi tích hợp & lệch tọa độ
1. **Chuẩn tọa độ GeoJSON:** Mọi Polygon/Point trong `grid.geojson` và `alerts.geojson` **phải ở hệ tọa độ WGS84 (`EPSG:4326`)**, thứ tự `[lon, lat]`. Nếu xuất sai sang UTM, bản đồ Leaflet sẽ vẽ lệch hoặc không thấy.
2. **Hiển thị lớp ảnh trên bản đồ web:** Vì trình duyệt không tự đọc `.tif`, Nhóm B nên xuất kèm `ortho_preview.png` và/hoặc `ndvi_preview.png` đúng khung tọa độ của `orthomosaic.tif`.
3. **Nhãn dữ liệu thật vs dữ liệu tổng hợp:** File `summary.json` từ dữ liệu thật không được đặt cờ `analysis_eligibility.synthetic = true`; nếu có cờ này (từ lệnh `agriscan demo`), hệ thống sẽ gắn nhãn cảnh báo dữ liệu tổng hợp.
4. **Tính nhất quán mã chuỗi:** `unit_code` trong `statistics.*` và `alerts.geojson` phải khớp chính xác với `properties.unit_code` trong `grid.geojson`.
5. **Không commit file nặng lên Git:** Chỉ chia sẻ gói output qua Google Drive / thư mục dùng chung.

---

## 4. Hướng dẫn chạy kiểm thử hệ thống trên máy local (Hybrid)

```powershell
# 1. Bật PostgreSQL/PostGIS local + Spring Boot Backend
cd platform
docker compose --profile local-db up -d --build

# 2. Chạy Frontend (mở terminal khác)
cd platform\frontend
npm run dev
```
- **Lưu ý CORS (`platform/.env`):** Đảm bảo biến `CORS_ALLOWED_ORIGINS` bao gồm đúng port Vite đang chạy (ví dụ: `CORS_ALLOWED_ORIGINS=http://localhost:5173,http://localhost:5174`). Nếu thiếu port, trình duyệt sẽ bị chặn `403 Forbidden`.
- **Dừng hệ thống sau khi test:** `docker compose --profile local-db down` (vẫn giữ nguyên volume dữ liệu PostgreSQL) và nhấn `Ctrl+C` ở terminal Vite.

---

## 5. Danh sách API chính của Nhóm C (Tham chiếu nhanh)

| Nhóm chức năng | Method & Endpoint | Mô tả |
| :--- | :--- | :--- |
| **Plot** | `GET/POST /api/plots`, `GET/PUT/DELETE /api/plots/{id}` | Quản lý vùng trồng (GeoJSON `EPSG:4326`) |
| **Survey** | `GET/POST /api/surveys`, `GET/PUT/DELETE /api/surveys/{id}` | Quản lý đợt khảo sát |
| **Upload kết quả B** | `POST /api/surveys/{id}/processing-results?replace=false` | Nhận gói đầu ra từ Nhóm B và import vào PostGIS |
| **Kết quả & file** | `GET /api/surveys/{id}/results`, `GET /api/surveys/{id}/files/{fileKey}` | Xem thống kê và tải file kết quả |
| **Alerts** | `GET /api/alerts`, `GET /api/alerts/{id}`, `PATCH /api/alerts/{id}/status` | Danh sách, lọc và cập nhật trạng thái cảnh báo |
| **Phiếu giao việc** | `GET /api/alerts/work-order/export?format=xlsx\|csv` | Xuất phiếu giao việc (`.xlsx` / `.csv`) |
| **Xác minh thực địa** | `GET/POST /api/field-checks`, `GET /api/field-checks/{id}/image` | Lưu/tra cứu biên bản xác minh thực địa kèm ảnh |

---

## 6. Checklist nghiệm thu tích hợp Tuần 7 (A + B + C)

- [ ] Có ít nhất 1 **Plot** và 2 **Survey** dữ liệu thật (cùng `cameraFilter`) để kiểm tra cả **thanh trượt thời gian** và **so sánh 2 đợt cạnh nhau**.
- [ ] `grid.geojson`, `alerts.geojson` và ảnh phủ `ortho_preview.png`/`ndvi_preview.png` **khớp tọa độ** trên nền bản đồ Leaflet.
- [ ] Không còn nhãn **`DEMO`** trên `/alerts`, `/map`, `/plots`, `/surveys` khi Backend đang chạy.
- [ ] Xuất được **Phiếu giao việc** (`.xlsx`, `.csv`, PDF) không lỗi tiếng Việt.
- [ ] Nhập được **Form xác minh thực địa** kèm ảnh minh chứng & GPS; cảnh báo tự chuyển `VERIFIED` và giữ nguyên dữ liệu sau khi tải lại trang (`F5`).
- [ ] Toàn bộ API trả đúng HTTP status (`200`/`201`) và không gặp lỗi CORS `403`.
