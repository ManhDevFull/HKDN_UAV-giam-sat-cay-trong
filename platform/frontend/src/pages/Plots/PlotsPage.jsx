import { useEffect, useRef, useState } from 'react';
import { plotService } from '../../services/plotService';

/**
 * Trích xuất geometry Polygon từ nội dung file GeoJSON.
 * Chấp nhận: geometry thuần, Feature, hoặc FeatureCollection (lấy Feature đầu tiên).
 * Trả về { geometry, properties } hoặc ném Error với thông báo tiếng Việt.
 */
export function extractPlotBoundary(rawText) {
  let doc;
  try {
    doc = JSON.parse(rawText);
  } catch {
    throw new Error('File không phải JSON hợp lệ. Vui lòng kiểm tra lại file GeoJSON.');
  }

  let geometry = null;
  let properties = {};

  if (doc.type === 'FeatureCollection' && Array.isArray(doc.features) && doc.features.length > 0) {
    geometry = doc.features[0].geometry;
    properties = doc.features[0].properties || {};
  } else if (doc.type === 'Feature') {
    geometry = doc.geometry;
    properties = doc.properties || {};
  } else if (doc.type === 'Polygon' || doc.type === 'MultiPolygon') {
    geometry = doc;
  }

  if (!geometry || (geometry.type !== 'Polygon' && geometry.type !== 'MultiPolygon')) {
    throw new Error(
      'File không chứa geometry Polygon/MultiPolygon hợp lệ. '
      + 'Backend chỉ chấp nhận ranh giới dạng Polygon (EPSG:4326).'
    );
  }

  // Backend chỉ nhận type Polygon — tự chuyển MultiPolygon có đúng 1 khối,
  // nhiều khối thì yêu cầu người dùng tách thành từng plot riêng.
  if (geometry.type === 'MultiPolygon') {
    if (geometry.coordinates.length !== 1) {
      throw new Error(
        `File chứa MultiPolygon ${geometry.coordinates.length} khối — backend chỉ nhận Polygon. `
        + 'Hãy tách từng khối thành vùng trồng riêng.'
      );
    }
    geometry = { type: 'Polygon', coordinates: geometry.coordinates[0] };
  }

  const rings = geometry.type === 'Polygon'
    ? geometry.coordinates
    : geometry.coordinates.flat();
  for (const ring of rings) {
    if (!Array.isArray(ring) || ring.length < 4
      || !ring.every((pt) => Array.isArray(pt) && pt.length >= 2
        && Number.isFinite(pt[0]) && Number.isFinite(pt[1]))) {
      throw new Error('Tọa độ trong file không đúng cấu trúc GeoJSON ([lon, lat], vòng ≥ 4 điểm).');
    }
  }

  return { geometry, properties };
}

const DEFAULT_POLYGON = JSON.stringify(
  {
    type: 'Polygon',
    coordinates: [
      [
        [106.7685, 10.8505],
        [106.7702, 10.8505],
        [106.7702, 10.8518],
        [106.7685, 10.8518],
        [106.7685, 10.8505],
      ],
    ],
  },
  null,
  2
);

export default function PlotsPage() {
  const [plots, setPlots] = useState([]);
  const [keyword, setKeyword] = useState('');
  const [error, setError] = useState('');
  const [form, setForm] = useState({
    name: '',
    cropType: '',
    ownerName: '',
    boundaryText: DEFAULT_POLYGON,
  });
  const [boundaryInfo, setBoundaryInfo] = useState(null);
  const fileInputRef = useRef(null);

  // Đọc file plot_boundary.geojson: tự phân tích và điền ranh giới + thông tin vào form
  const handleBoundaryFile = async (e) => {
    const file = e.target.files?.[0];
    e.target.value = ''; // cho phép chọn lại cùng một file
    if (!file) return;
    setError('');
    try {
      const rawText = await file.text();
      const { geometry, properties } = extractPlotBoundary(rawText);
      setForm((prev) => ({
        ...prev,
        boundaryText: JSON.stringify(geometry, null, 2),
        // Điền sẵn tên / loại cây từ properties nếu form đang trống
        name: prev.name || properties.name || properties.plot_name || '',
        cropType: prev.cropType || properties.crop_type || '',
        ownerName: prev.ownerName || properties.owner_name || '',
      }));
      const ring = geometry.type === 'Polygon'
        ? geometry.coordinates[0]
        : geometry.coordinates[0][0];
      const lons = ring.map((pt) => pt[0]);
      const lats = ring.map((pt) => pt[1]);
      setBoundaryInfo({
        fileName: file.name,
        geometryType: geometry.type,
        vertexCount: geometry.type === 'Polygon'
          ? geometry.coordinates[0].length
          : geometry.coordinates.reduce((sum, poly) => sum + poly[0].length, 0),
        lonRange: [Math.min(...lons), Math.max(...lons)],
        latRange: [Math.min(...lats), Math.max(...lats)],
      });
    } catch (err) {
      setBoundaryInfo(null);
      setError(err.message || 'Không thể đọc file GeoJSON.');
    }
  };

  const loadPlots = async (search = keyword) => {
    setError('');
    try {
      const res = await plotService.list({ keyword: search });
      setPlots(res.items);
    } catch (err) {
      setError(err.message || 'Không thể tải danh sách vùng trồng từ Backend.');
    }
  };

  useEffect(() => {
    loadPlots('');
  }, []);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    try {
      const boundary = JSON.parse(form.boundaryText);
      await plotService.create({
        name: form.name,
        cropType: form.cropType,
        ownerName: form.ownerName || null,
        boundary,
      });
      setForm({ ...form, name: '', cropType: '', ownerName: '' });
      await loadPlots();
    } catch (err) {
      setError(err.message);
    }
  };

  const handleDelete = async (id) => {
    setError('');
    try {
      await plotService.remove(id);
      await loadPlots();
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div>
      <div className="page-header">
        <h2>Quản lý Vùng trồng (Plots)</h2>
        <form
          onSubmit={(e) => {
            e.preventDefault();
            loadPlots(keyword);
          }}
          style={{ display: 'flex', gap: 8 }}
        >
          <input
            type="text"
            placeholder="Tìm tên vườn, cây trồng..."
            value={keyword}
            onChange={(e) => setKeyword(e.target.value)}
            style={{ padding: '8px 10px', borderRadius: 6, border: '1px solid #d1d5db' }}
          />
          <button type="submit" className="btn">
            Tìm kiếm
          </button>
        </form>
      </div>

      {error && (
        <div className="demo-banner" style={{ background: '#fee2e2', borderColor: '#ef4444', color: '#991b1b' }}>
          {error}
        </div>
      )}

      <div className="card" style={{ marginBottom: 20 }}>
        <h3>Thêm vùng trồng mới</h3>
        <form onSubmit={handleSubmit}>
          <div className="form-grid" style={{ marginBottom: 12 }}>
            <label className="form-field">
              <span>Tên vùng trồng *</span>
              <input
                required
                value={form.name}
                onChange={(e) => setForm({ ...form, name: e.target.value })}
                placeholder="VD: Vườn Lúa ST25 - Khu A1"
              />
            </label>
            <label className="form-field">
              <span>Loại cây trồng *</span>
              <input
                required
                value={form.cropType}
                onChange={(e) => setForm({ ...form, cropType: e.target.value })}
                placeholder="VD: Lúa ST25"
              />
            </label>
            <label className="form-field">
              <span>Chủ hộ / HTX</span>
              <input
                value={form.ownerName}
                onChange={(e) => setForm({ ...form, ownerName: e.target.value })}
                placeholder="VD: HTX Tân Bình"
              />
            </label>
          </div>

          <label className="form-field" style={{ marginBottom: 12 }}>
            <span>Ranh giới GeoJSON Polygon (EPSG:4326) *</span>
            <div style={{ display: 'flex', gap: 8, alignItems: 'center', flexWrap: 'wrap' }}>
              <button
                type="button"
                className="btn"
                onClick={() => fileInputRef.current?.click()}
              >
                📂 Tải file plot_boundary.geojson
              </button>
              {boundaryInfo && (
                <span style={{ fontSize: '0.82rem', color: '#059669' }}>
                  ✓ Đã nạp <strong>{boundaryInfo.fileName}</strong> — {boundaryInfo.geometryType},{' '}
                  {boundaryInfo.vertexCount} điểm đỉnh
                </span>
              )}
              {form.boundaryText !== DEFAULT_POLYGON && !boundaryInfo && (
                <span style={{ fontSize: '0.82rem', color: '#6b7280' }}>
                  (đã nhập tay hoặc chỉnh sửa)
                </span>
              )}
            </div>
            <input
              ref={fileInputRef}
              type="file"
              accept=".geojson,.json,application/geo+json,application/json"
              style={{ display: 'none' }}
              onChange={handleBoundaryFile}
            />
            <textarea
              rows={5}
              required
              value={form.boundaryText}
              onChange={(e) => {
                setForm({ ...form, boundaryText: e.target.value });
                if (boundaryInfo) setBoundaryInfo(null);
              }}
              style={{ fontFamily: 'monospace', fontSize: '0.84rem' }}
            />
            <span style={{ fontSize: '0.78rem', color: '#6b7280' }}>
              Hỗ trợ cả file FeatureCollection / Feature (tự tách geometry) hoặc geometry thuần.
              Tọa độ [kinh độ, vĩ độ]. Nếu properties có <code>name</code> / <code>crop_type</code>, form sẽ tự điền.
            </span>
          </label>

          <button type="submit" className="btn btn-primary">
            Tạo Plot mới
          </button>
        </form>
      </div>

      <table className="data-table">
        <thead>
          <tr>
            <th>Tên vùng trồng</th>
            <th>Cây trồng</th>
            <th>Chủ sở hữu</th>
            <th>Diện tích (m²)</th>
            <th>Hành động</th>
          </tr>
        </thead>
        <tbody>
          {plots.map((plot) => (
            <tr key={plot.id}>
              <td>{plot.name}</td>
              <td>{plot.cropType}</td>
              <td>{plot.ownerName || '—'}</td>
              <td>{plot.areaM2 ? Number(plot.areaM2).toLocaleString('vi-VN') : '—'}</td>
              <td>
                <button
                  type="button"
                  className="btn btn-danger"
                  onClick={() => handleDelete(plot.id)}
                >
                  Xóa
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
