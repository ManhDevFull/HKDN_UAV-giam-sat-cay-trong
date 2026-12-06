# AgriScan Platform — Database (PostgreSQL + PostGIS)

Thư mục chứa tài liệu và script schema tổng hợp cho cơ sở dữ liệu không gian PostgreSQL 16 + PostGIS 3.4.

- `schema.sql`: Schema tham chiếu tổng hợp toàn bộ 6 bảng (`plots`, `surveys`, `analysis_units`, `index_values`, `alerts`, `field_checks`).
- Các file migration chính thức do Flyway quản lý nằm tại `../backend/src/main/resources/db/migration/V1__*.sql` đến `V6__*.sql`.
- Toàn bộ cột `GEOMETRY` sử dụng hệ quy chiếu **EPSG:4326 (WGS 84)** và các bảng lịch sử dùng `ON DELETE RESTRICT`.
