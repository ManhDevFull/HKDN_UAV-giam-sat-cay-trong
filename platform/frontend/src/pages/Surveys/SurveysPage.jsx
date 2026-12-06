import { useEffect, useState } from 'react';
import { plotService } from '../../services/plotService';
import { surveyService } from '../../services/surveyService';

const METHODS = ['drone', 'handheld', 'pole', 'fixed'];

export default function SurveysPage() {
  const [plots, setPlots] = useState([]);
  const [selectedPlotId, setSelectedPlotId] = useState('');
  const [surveys, setSurveys] = useState([]);
  const [isDemo, setIsDemo] = useState(false);
  const [error, setError] = useState('');
  const [form, setForm] = useState({
    surveyCode: '',
    acquisitionMethod: 'drone',
    operator: '',
    cameraModel: '',
    cameraFilter: '',
    startedAt: new Date().toISOString().slice(0, 16),
  });

  useEffect(() => {
    plotService.list({ size: 50 }).then((res) => {
      setPlots(res.items);
      if (res.items.length > 0) {
        setSelectedPlotId(res.items[0].id);
      }
    });
  }, []);

  useEffect(() => {
    if (!selectedPlotId) return;
    surveyService.listByPlot(selectedPlotId).then((res) => {
      setSurveys(res.items);
      setIsDemo(res.isDemo);
    });
  }, [selectedPlotId]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    try {
      await surveyService.create({
        plotId: selectedPlotId,
        surveyCode: form.surveyCode,
        startedAt: new Date(form.startedAt).toISOString(),
        acquisitionMethod: form.acquisitionMethod,
        operator: form.operator || null,
        cameraModel: form.cameraModel || null,
        cameraFilter: form.cameraFilter || null,
      });
      setForm({ ...form, surveyCode: '' });
      const res = await surveyService.listByPlot(selectedPlotId);
      setSurveys(res.items);
      setIsDemo(res.isDemo);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div>
      <div className="page-header">
        <h2>Quản lý Đợt khảo sát (Surveys)</h2>
        <select
          value={selectedPlotId}
          onChange={(e) => setSelectedPlotId(e.target.value)}
          style={{ padding: '8px 10px', borderRadius: 6, border: '1px solid #d1d5db' }}
        >
          {plots.map((p) => (
            <option key={p.id} value={p.id}>
              {p.name}
            </option>
          ))}
        </select>
      </div>

      {isDemo && (
        <div className="demo-banner">
          <strong>Chế độ DEMO:</strong> Đang hiển thị lịch sử khảo sát mẫu từ <code>surveys.mock.json</code>.
        </div>
      )}

      {error && (
        <div className="demo-banner" style={{ background: '#fee2e2', borderColor: '#ef4444', color: '#991b1b' }}>
          {error}
        </div>
      )}

      <div className="card" style={{ marginBottom: 20 }}>
        <h3>Tạo đợt khảo sát mới</h3>
        <form onSubmit={handleSubmit}>
          <div className="form-grid" style={{ marginBottom: 12 }}>
            <label className="form-field">
              <span>Mã khảo sát (survey_code) *</span>
              <input
                required
                value={form.surveyCode}
                onChange={(e) => setForm({ ...form, surveyCode: e.target.value })}
                placeholder="VD: SRV-20261125-01"
              />
            </label>
            <label className="form-field">
              <span>Phương thức thu thập *</span>
              <select
                value={form.acquisitionMethod}
                onChange={(e) => setForm({ ...form, acquisitionMethod: e.target.value })}
              >
                {METHODS.map((m) => (
                  <option key={m} value={m}>
                    {m}
                  </option>
                ))}
              </select>
            </label>
            <label className="form-field">
              <span>Thời gian bắt đầu *</span>
              <input
                type="datetime-local"
                required
                value={form.startedAt}
                onChange={(e) => setForm({ ...form, startedAt: e.target.value })}
              />
            </label>
            <label className="form-field">
              <span>Người vận hành</span>
              <input
                value={form.operator}
                onChange={(e) => setForm({ ...form, operator: e.target.value })}
                placeholder="VD: Nguyễn Văn An"
              />
            </label>
            <label className="form-field">
              <span>Camera / Cảm biến</span>
              <input
                value={form.cameraModel}
                onChange={(e) => setForm({ ...form, cameraModel: e.target.value })}
                placeholder="VD: Mavic 3 Multispectral"
              />
            </label>
            <label className="form-field">
              <span>Bộ lọc (Filter)</span>
              <input
                value={form.cameraFilter}
                onChange={(e) => setForm({ ...form, cameraFilter: e.target.value })}
                placeholder="VD: NIR + RedEdge"
              />
            </label>
          </div>
          <button type="submit" className="btn btn-primary" disabled={!selectedPlotId}>
            Tạo Survey
          </button>
        </form>
      </div>

      <table className="data-table">
        <thead>
          <tr>
            <th>Mã khảo sát</th>
            <th>Phương thức</th>
            <th>Người vận hành</th>
            <th>Thiết bị</th>
            <th>Trạng thái</th>
          </tr>
        </thead>
        <tbody>
          {surveys.map((s) => (
            <tr key={s.id}>
              <td>
                {s.surveyCode}{' '}
                {s.demoLabel && (
                  <span style={{ color: '#b45309', fontSize: '0.78rem', fontWeight: 600 }}>[DEMO]</span>
                )}
              </td>
              <td>{s.acquisitionMethod}</td>
              <td>{s.operator || '—'}</td>
              <td>{s.cameraModel || '—'}</td>
              <td>
                <strong>{s.processingStatus}</strong>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}
