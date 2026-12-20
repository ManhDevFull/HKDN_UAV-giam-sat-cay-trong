# AgriScan

- [Nhóm A — thu thập ảnh](acquisition/readme.md)
- [Nhóm B — xử lý ảnh, bản đồ và cảnh báo](processing/README.md)
- [Nhóm C — backend/frontend](platform/readme.md)

- [Chuẩn bị ảnh tối, tấm tham chiếu, kiểm tra phơi sáng và chạy các Lab](BaiLab/README.md)

## Chạy nhóm B (Linux, tại thư mục gốc repo)

Cần Python 3.10+, Docker Engine đang chạy và tài khoản dùng được `docker info`; khuyến nghị RAM 16 GB trở lên.

```bash
python -m venv processing/.venv
processing/.venv/bin/python -m pip install -e ./processing
docker pull opendronemap/odm:3.5.6
processing/.venv/bin/agriscan process --input assets --experimental
```

Đầu vào: `assets/metadata.json`, `assets/raw/*.RAW` và JPG cùng lần chụp có GPS. Cần khai báo ảnh tối, tấm trắng và ROI trong `calibration_target`. RAW phải là MAPIR Survey3W RGN, các ảnh cùng khu vực có chồng lấn.

Kết quả: `processing/output/assets/manifest.json`, bản đồ NDVI/lưới và cảnh báo GeoJSON/CSV. Chạy lại thay bộ kết quả cũ khi thành công; thất bại giữ nguyên kết quả cũ. Không đưa ảnh hay output lên Git.

Chạy thử nhanh, không cần ảnh/Docker:

```bash
processing/.venv/bin/agriscan demo
```

Demo dùng dữ liệu giả và không chạy ODM. `--experimental` cho phép NDVI tương đối khi chưa có tấm chuẩn; chưa xác minh sai số phản xạ <5%, không so sánh khác buổi. Chi tiết lệnh/cấu hình: [processing/README.md](processing/README.md).

## Kiểm thử tự động (Automated Testing)

### 1. Nhóm A — Thu thập dữ liệu (`acquisition/`)

```bash
pip install -r acquisition/data-importer/requirements.txt -r acquisition/metadata-tool/requirements.txt
pytest -q acquisition/data-importer/tests acquisition/metadata-tool/tests
```

### 2. Nhóm B — Xử lý ảnh & Phân tích (`processing/`)

```bash
python -m pip install -e "./processing[dev]"
cd processing && pytest -q tests
```

Kiểm tra cú pháp và chuẩn PEP 8 (cần `ruff`):

```bash
python -m compileall -q acquisition processing
ruff check acquisition processing --select F,W,E --ignore E501
```

### 3. Nhóm C — Backend & Frontend (`platform/`)

**Backend (Spring Boot — 32 JUnit tests):**

```bash
cd platform/backend
mvn test
```

Nếu máy chưa cài JDK/Maven, chạy trực tiếp bằng Docker:

```powershell
docker run --rm -v "${PWD}\platform\backend:/app" -v "${HOME}\.m2\repository:/root/.m2/repository" -w /app maven:3.9.9-eclipse-temurin-17 mvn -o test
```

**Frontend (React + Vite — 6 unit tests & build):**

```bash
cd platform/frontend
npm test
npm run build
```
