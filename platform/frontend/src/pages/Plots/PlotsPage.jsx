import { useEffect, useState } from 'react';
import { plotService } from '../../services/plotService';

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
  const [isDemo, setIsDemo] = useState(false);
  const [error, setError] = useState('');
  const [form, setForm] = useState({
    name: '',
    cropType: '',
    ownerName: '',
    boundaryText: DEFAULT_POLYGON,
  });

  const loadPlots = async (search = keyword) => {
    setError('');
    try {
      const res = await plotService.list({ keyword: search });
      setPlots(res.items);
      setIsDemo(res.isDemo);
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

      {isDemo && (
        <div className="demo-banner">
          <strong>Chế độ DEMO:</strong> Backend chưa sẵn sàng — danh sách đang dùng dữ liệu mẫu{' '}
          <code>plots.mock.json</code>. Cần bật Backend để tạo/xóa Plot thật.
        </div>
      )}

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
            <textarea
              rows={5}
              required
              value={form.boundaryText}
              onChange={(e) => setForm({ ...form, boundaryText: e.target.value })}
              style={{ fontFamily: 'monospace', fontSize: '0.84rem' }}
            />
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
              <td>
                {plot.name}{' '}
                {plot.demoLabel && (
                  <span style={{ color: '#b45309', fontSize: '0.78rem', fontWeight: 600 }}>[DEMO]</span>
                )}
              </td>
              <td>{plot.cropType}</td>
              <td>{plot.ownerName || '—'}</td>
              <td>{plot.areaM2 ? Number(plot.areaM2).toLocaleString('vi-VN') : '—'}</td>
              <td>
                <button
                  type="button"
                  className="btn btn-danger"
                  disabled={Boolean(plot.demoLabel)}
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
