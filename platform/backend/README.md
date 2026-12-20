# AgriScan Platform — Backend (Spring Boot)

Dịch vụ REST API và quản lý dữ liệu không gian cho dự án **AgriScan** (Nhóm C).

## 1. Tech Stack
- **Java 17+ / Spring Boot 3.x**
- Spring Web, Spring Data JPA, Hibernate Spatial (JTS)
- PostgreSQL 16 + PostGIS 3.4 (hệ quy chiếu **EPSG:4326**)
- Flyway Migrations (`src/main/resources/db/migration/V1` → `V7`)

## 2. Khởi tạo dữ liệu thật tự động (`RealDataBootstrapSeeder`)
- Khi chạy với CSDL trống (`agriscan.seed.enabled=true`, mặc định bật), backend tự đọc 3 gói bàn giao từ Nhóm B trong `SEED_DATA_DIR` (mặc định `../seed-data`, trong Docker là `/app/seed-data`): `bo2_lagai`, `bo3_lagai`, `bo4_saidat`.
- Nếu kết nối CSDL đã có bản ghi nhưng thiếu file ảnh preview/GeoJSON cục bộ, seeder tự khôi phục tệp vào `STORAGE_ROOT`.

## 3. Các nhóm REST API chính
- **Vùng trồng (`/api/plots`)**: `GET/POST /api/plots`, `GET/PUT/DELETE /api/plots/{id}`, `GET /api/plots/{id}/surveys`.
- **Đợt khảo sát & Kết quả xử lý (`/api/surveys`)**:
  - `GET/POST /api/surveys`, `GET/PUT/DELETE /api/surveys/{id}`
  - `POST /api/surveys/{id}/processing-results` (multipart upload: `ortho_preview`, `ndvi_preview`, `grid`, `statistics`, `alerts`, `processing_report`)
  - `GET /api/surveys/{id}/results`, `GET /api/surveys/{id}/files/{fileKey}`
- **Cảnh báo & Phiếu giao việc (`/api/alerts`)**: `GET /api/alerts`, `GET /api/alerts/{id}`, `PATCH /api/alerts/{id}/status`, `GET /api/alerts/work-order/export`.
- **Kiểm chứng thực địa (`/api/field-checks`)**: `GET /api/field-checks`, `POST /api/field-checks` (multipart kèm ảnh hiện trường), `POST /api/field-checks/json`, `GET /api/field-checks/{id}/image`.

Chi tiết gọi thử API xem thêm tại [survey-api.http](survey-api.http).

## 4. Chạy cục bộ & Kiểm thử
1. Sao chép `.env.example` thành `.env` (cấu hình `DB_URL`, `DB_USERNAME`, `DB_PASSWORD`, `STORAGE_ROOT`, `SEED_DATA_DIR`).
2. Đảm bảo PostgreSQL/PostGIS đang chạy (`docker compose --profile local-db up -d` tại `platform/`).
3. Khởi chạy backend:
   ```bash
   mvn spring-boot:run
   ```
4. Chạy bộ 32 kiểm thử tự động JUnit:
   ```bash
   mvn test
   ```
