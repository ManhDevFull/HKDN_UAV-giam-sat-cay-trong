# Acquisition — Nhóm A (Thu thập dữ liệu & Hiện trường)

Thư mục chứa các công cụ và tài liệu chuẩn hóa dữ liệu đầu vào cho dự án **AgriScan** trước khi bàn giao cho Nhóm B.

## Cấu trúc hiện tại
- `metadata-tool/`: Công cụ sinh và kiểm tra `metadata.json` cho mỗi đợt khảo sát.
- `data-importer/`: Script nhập dữ liệu an toàn từ thẻ SD (copy không sửa gốc, sinh SHA-256, `image_manifest.csv`, `import-report.json`).

> **Lưu ý:** Không commit file ảnh RAW/JPG dung lượng lớn hoặc dữ liệu khảo sát thật lên Git.
