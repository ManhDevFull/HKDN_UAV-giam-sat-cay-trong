import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { alertService } from '../../services/alertService';
import { plotService } from '../../services/plotService';
import { surveyService } from '../../services/surveyService';

const ALERT_STATUSES = ['PENDING', 'ASSIGNED', 'INSPECTING', 'VERIFIED', 'DISMISSED'];
const SEVERITY_OPTIONS = [
  { value: '', label: 'Tất cả mức độ' },
  { value: 'high', label: 'Cao (high)' },
  { value: 'medium', label: 'Trung bình (medium)' },
  { value: 'low', label: 'Thấp (low)' },
];

export default function AlertsPage() {
  const navigate = useNavigate();
  const [plots, setPlots] = useState([]);
  const [surveys, setSurveys] = useState([]);
  const [alerts, setAlerts] = useState([]);
  const [total, setTotal] = useState(0);
  const [isDemo, setIsDemo] = useState(false);
  const [loading, setLoading] = useState(false);

  const [filterPlotId, setFilterPlotId] = useState('');
  const [filterSurveyId, setFilterSurveyId] = useState('');
  const [filterStatus, setFilterStatus] = useState('');
  const [filterSeverity, setFilterSeverity] = useState('');
  const [updatingId, setUpdatingId] = useState(null);
  const [errorMsg, setErrorMsg] = useState('');

  useEffect(() => {
    plotService.list({ size: 50 }).then((res) => setPlots(res.items));
    surveyService.list({ size: 50 }).then((res) => setSurveys(res.items));
  }, []);

  const loadAlerts = async () => {
    setLoading(true);
    setErrorMsg('');
    const res = await alertService.list({
      plotId: filterPlotId,
      surveyId: filterSurveyId,
      status: filterStatus,
      severity: filterSeverity,
      size: 50,
    });
    setAlerts(res.items);
    setTotal(res.total);
    setIsDemo(res.isDemo);
    setLoading(false);
  };

  useEffect(() => {
    loadAlerts();
  }, [filterPlotId, filterSurveyId, filterStatus, filterSeverity]);

  const handleStatusChange = async (alert, nextStatus) => {
    if (isDemo || alert.demoLabel) return;
    setUpdatingId(alert.id);
    setErrorMsg('');
    try {
      const updated = await alertService.updateStatus(alert.id, nextStatus);
      setAlerts((prev) => prev.map((item) => (item.id === alert.id ? updated : item)));
    } catch (err) {
      setErrorMsg(err.response?.data?.message || 'Không thể cập nhật trạng thái cảnh báo.');
    } finally {
      setUpdatingId(null);
    }
  };

  const handleJumpToMap = (alert) => {
    const params = new URLSearchParams();
    if (alert.plotId) params.set('plotId', alert.plotId);
    if (alert.surveyId) params.set('surveyId', alert.surveyId);
    if (alert.id) params.set('alertId', alert.id);
    navigate(`/map?${params.toString()}`, {
      state: {
        focusAlert: alert,
      },
    });
  };

  const filteredSurveys = filterPlotId
    ? surveys.filter((s) => s.plotId === filterPlotId)
    : surveys;

  return (
    <div>
      <div className="page-header" style={{ flexWrap: 'wrap' }}>
        <div>
          <h2>Danh sách cảnh báo bất thường ({total})</h2>
          {isDemo && (
            <span style={{ color: '#b45309', fontWeight: 600, fontSize: '0.85rem' }}>
              Chế độ DEMO — chưa kết nối Backend
            </span>
          )}
        </div>
        <button type="button" className="btn" onClick={loadAlerts}>
          Làm mới
        </button>
      </div>

      {errorMsg && (
        <div className="demo-banner" style={{ background: '#fee2e2', borderColor: '#dc2626', color: '#991b1b' }}>
          {errorMsg}
        </div>
      )}

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="map-toolbar">
          <label className="toolbar-field">
            <span>Vùng trồng:</span>
            <select
              value={filterPlotId}
              onChange={(e) => {
                setFilterPlotId(e.target.value);
                setFilterSurveyId('');
              }}
            >
              <option value="">Tất cả Plot</option>
              {plots.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>

          <label className="toolbar-field">
            <span>Đợt khảo sát:</span>
            <select
              value={filterSurveyId}
              onChange={(e) => setFilterSurveyId(e.target.value)}
            >
              <option value="">Tất cả Survey</option>
              {filteredSurveys.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.surveyCode}
                </option>
              ))}
            </select>
          </label>

          <label className="toolbar-field">
            <span>Mức độ:</span>
            <select
              value={filterSeverity}
              onChange={(e) => setFilterSeverity(e.target.value)}
            >
              {SEVERITY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>
                  {opt.label}
                </option>
              ))}
            </select>
          </label>

          <label className="toolbar-field">
            <span>Trạng thái:</span>
            <select
              value={filterStatus}
              onChange={(e) => setFilterStatus(e.target.value)}
            >
              <option value="">Tất cả trạng thái</option>
              {ALERT_STATUSES.map((st) => (
                <option key={st} value={st}>
                  {st}
                </option>
              ))}
            </select>
          </label>
        </div>
      </div>

      <table className="data-table">
        <thead>
          <tr>
            <th>Mã cảnh báo</th>
            <th>Vùng trồng / Survey</th>
            <th>Ô lưới</th>
            <th>Chỉ số</th>
            <th>Mức độ</th>
            <th>Ưu tiên</th>
            <th>Trạng thái</th>
            <th>Vị trí</th>
          </tr>
        </thead>
        <tbody>
          {loading ? (
            <tr>
              <td colSpan={8} style={{ textAlign: 'center', color: '#6b7280' }}>
                Đang tải danh sách cảnh báo...
              </td>
            </tr>
          ) : alerts.length === 0 ? (
            <tr>
              <td colSpan={8} style={{ textAlign: 'center', color: '#6b7280' }}>
                Chưa có cảnh báo nào khớp bộ lọc.
              </td>
            </tr>
          ) : (
            alerts.map((alert) => {
              const sev = (alert.severity || 'low').toLowerCase();
              return (
                <tr
                  key={alert.id}
                  className="clickable-row"
                  onClick={() => handleJumpToMap(alert)}
                  title="Click để nhảy đến vị trí cảnh báo trên bản đồ"
                >
                  <td>
                    <strong>{alert.alertCode}</strong>
                    {alert.reason && (
                      <div style={{ fontSize: '0.78rem', color: '#6b7280', marginTop: 2 }}>
                        {alert.reason}
                      </div>
                    )}
                  </td>
                  <td>
                    <div>{alert.plotName}</div>
                    <small style={{ color: '#6b7280' }}>{alert.surveyCode}</small>
                  </td>
                  <td>
                    <code>{alert.unitCode}</code>
                  </td>
                  <td>
                    <b>{alert.indexName}</b>:{' '}
                    {alert.observedValue != null ? Number(alert.observedValue).toFixed(3) : '—'}
                    {alert.referenceValue != null && (
                      <span style={{ color: '#6b7280' }}>
                        {' '}
                        / {Number(alert.referenceValue).toFixed(3)}
                      </span>
                    )}
                  </td>
                  <td>
                    <span className={`severity-badge ${sev}`}>{sev.toUpperCase()}</span>
                  </td>
                  <td>
                    <strong>
                      {alert.priorityScore != null ? Number(alert.priorityScore).toFixed(1) : '—'}
                    </strong>
                  </td>
                  <td onClick={(e) => e.stopPropagation()}>
                    <select
                      value={alert.status}
                      disabled={isDemo || alert.demoLabel || updatingId === alert.id}
                      onChange={(e) => handleStatusChange(alert, e.target.value)}
                      className="status-select"
                    >
                      {ALERT_STATUSES.map((st) => (
                        <option key={st} value={st}>
                          {st}
                        </option>
                      ))}
                    </select>
                  </td>
                  <td onClick={(e) => e.stopPropagation()}>
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      onClick={() => handleJumpToMap(alert)}
                    >
                      Xem trên bản đồ
                    </button>
                  </td>
                </tr>
              );
            })
          )}
        </tbody>
      </table>
    </div>
  );
}
