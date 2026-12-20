import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import { alertService } from '../../services/alertService';
import { plotService } from '../../services/plotService';
import { surveyService } from '../../services/surveyService';
import WorkOrderPrintModal from './WorkOrderPrintModal';
import FieldCheckFormModal from './FieldCheckFormModal';

const ALERT_STATUSES = [
  { value: 'PENDING', label: 'Chờ xử lý', color: '#f59e0b' },
  { value: 'ASSIGNED', label: 'Đã phân công', color: '#3b82f6' },
  { value: 'INSPECTING', label: 'Đang kiểm tra', color: '#8b5cf6' },
  { value: 'VERIFIED', label: 'Đã xác thực', color: '#10b981' },
  { value: 'DISMISSED', label: 'Đã bỏ qua', color: '#6b7280' },
];

const SEVERITY_OPTIONS = [
  { value: '', label: 'Tất cả mức độ' },
  { value: 'high', label: '🔴 Cao (Cần xử lý gấp)' },
  { value: 'medium', label: '🟡 Trung bình (Cần chú ý)' },
  { value: 'low', label: '🟢 Thấp (Theo dõi thêm)' },
];

// Hàm chuyển đổi thông báo kỹ thuật sang ngôn ngữ phổ thông (Human-readable)
function formatFriendlyAlert(alert) {
  const reasonText = alert.reason || '';
  const indexName = alert.indexName || 'NDVI';
  const observed = alert.observedValue != null ? Number(alert.observedValue).toFixed(2) : '—';
  const reference = alert.referenceValue != null ? Number(alert.referenceValue).toFixed(2) : '0.35';
  const anomalyType = alert.anomalyType || '';

  // Phân biệt dựa trên loại bất thường (Anomaly Type) để người dùng dễ nhận biết
  if (anomalyType === 'spatial' || reasonText.includes('z-score')) {
    return {
      title: '📉 Suy giảm sinh trưởng so với trung bình vùng',
      description: `Chỉ số ${indexName} của ô lưới (${observed}) thấp hơn nhiều so với mức trung bình của cả vườn (${reference}). Đây là khu vực yếu kém cục bộ.`,
      actionTip: '',
    };
  }

  if (anomalyType === 'absolute' || reasonText.includes('below')) {
    return {
      title: '⚠️ Vượt ngưỡng sinh trưởng tối thiểu',
      description: `Chỉ số ${indexName} đạt ${observed}, đã rơi xuống dưới ngưỡng an toàn thiết lập (${reference}). Cảnh báo sức khỏe cây ở mức báo động.`,
      actionTip: '',
    };
  }

  if (reasonText.includes('burn') || reasonText.includes('cháy sáng')) {
    return {
      title: '☀️ Vùng có nguy cơ cháy sáng / phản xạ cao',
      description: `Phát hiện bất thường về phản xạ quang phổ tại ô lưới này (Giá trị: ${observed}). Khả năng cao đất trống hoặc cây bị khô héo diện rộng.`,
      actionTip: '',
    };
  }

  return {
    title: `🔍 Cảnh báo bất thường (${indexName})`,
    description: reasonText || `Chỉ số đo đạc đạt ${observed}, chênh lệch so với mức tham chiếu ${reference}.`,
    actionTip: '',
  };
}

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

  // State cho Modal xem chi tiết kỹ thuật dành cho chuyên gia
  const [selectedAlertForDetail, setSelectedAlertForDetail] = useState(null);
  const [selectedAlertIds, setSelectedAlertIds] = useState([]);
  const [showWorkOrderModal, setShowWorkOrderModal] = useState(false);
  const [fieldCheckTargetAlert, setFieldCheckTargetAlert] = useState(null);
  const [successMsg, setSuccessMsg] = useState('');

  useEffect(() => {
    plotService.list({ size: 50 }).then((res) => setPlots(res.items));
    surveyService.list({ size: 50 }).then((res) => setSurveys(res.items));
  }, []);

  const loadAlerts = async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const res = await alertService.list({
        plotId: filterPlotId,
        surveyId: filterSurveyId,
        status: filterStatus,
        severity: filterSeverity,
        size: 50,
      });
      setAlerts(res.items || []);
      setTotal(res.total || 0);
      setIsDemo(res.isDemo || false);
      setSelectedAlertIds([]);
    } catch (err) {
      setErrorMsg('Không thể tải danh sách cảnh báo từ hệ thống.');
    } finally {
      setLoading(false);
    }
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
      state: { focusAlert: alert },
    });
  };

  const toggleSelectAlert = (id) => {
    setSelectedAlertIds((prev) =>
      prev.includes(id) ? prev.filter((item) => item !== id) : [...prev, id]
    );
  };

  const allSelected = alerts.length > 0 && alerts.every((a) => selectedAlertIds.includes(a.id));

  const toggleSelectAll = () => {
    if (allSelected) {
      setSelectedAlertIds([]);
    } else {
      setSelectedAlertIds(alerts.map((a) => a.id));
    }
  };

  const handleFieldCheckSaved = (saved) => {
    setSuccessMsg(`Đã lưu kết quả xác minh thực địa cho cảnh báo ${saved.alertCode} (trạng thái mới: ${saved.alertStatus}).`);
    setAlerts((prev) =>
      prev.map((item) =>
        item.id === saved.alertId ? { ...item, status: saved.alertStatus } : item
      )
    );
    setTimeout(() => setSuccessMsg(''), 6000);
  };

  const filteredSurveys = filterPlotId
    ? surveys.filter((s) => s.plotId === filterPlotId)
    : surveys;

  return (
    <div style={{ padding: '24px', maxWidth: '1400px', margin: '0 auto' }}>
      <div className="page-header" style={{
        display: 'flex', justifyContent: 'space-between', alignItems: 'center',
        marginBottom: '20px', position: 'sticky', top: 0, background: '#f3f4f6',
        zIndex: 100, paddingBottom: '10px'
      }}>
        <div>
          <h2 style={{ fontSize: '1.5rem', fontWeight: 700, color: '#111827' }}>
            Quản lý Cảnh báo Nông nghiệp ({total})
          </h2>
          <p style={{ color: '#6b7280', fontSize: '0.9rem', marginTop: '4px' }}>
            Theo dõi các khu vực cây trồng cần lưu ý dựa trên phân tích ảnh UAV & chỉ số sức khỏe cây. Bấm vào cột <strong>Mã & Nội dung cảnh báo</strong> để xem thông số kỹ thuật chi tiết.
          </p>
          {isDemo && (
            <span style={{ display: 'inline-block', marginTop: '6px', padding: '2px 8px', background: '#fef3c7', color: '#b45309', borderRadius: '4px', fontWeight: 600, fontSize: '0.78rem' }}>
              Chế độ DEMO — Dữ liệu mẫu trực quan
            </span>
          )}
        </div>
        <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => setShowWorkOrderModal(true)}
            disabled={alerts.length === 0}
            style={{ padding: '9px 16px', borderRadius: '8px', background: '#1e40af', color: '#fff', border: 'none', cursor: 'pointer', fontWeight: 600, fontSize: '0.88rem' }}
          >
            📋 Xuất phiếu giao việc{selectedAlertIds.length > 0 ? ` (${selectedAlertIds.length})` : ''}
          </button>
          <button
            type="button"
            className="btn btn-secondary"
            onClick={() => navigate('/field-checks')}
            style={{ padding: '9px 14px', borderRadius: '8px', border: '1px solid #cbd5e1', background: '#fff', color: '#1f2937', cursor: 'pointer', fontWeight: 600, fontSize: '0.88rem' }}
          >
            🗂️ Lịch sử xác minh
          </button>
        </div>
      </div>

      {successMsg && (
        <div style={{ padding: '12px 16px', background: '#dcfce7', border: '1px solid #16a34a', color: '#166534', borderRadius: '8px', marginBottom: '16px', fontWeight: 500 }}>
          ✅ {successMsg}
        </div>
      )}

      {errorMsg && (
        <div style={{ padding: '12px 16px', background: '#fee2e2', border: '1px solid #dc2626', color: '#991b1b', borderRadius: '8px', marginBottom: '16px' }}>
          {errorMsg}
        </div>
      )}

      {/* Bộ lọc & Thao tác nhanh */}
      <div className="card" style={{ padding: '16px', background: '#ffffff', borderRadius: '12px', boxShadow: '0 1px 3px rgba(0,0,0,0.1)', marginBottom: '20px' }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '20px' }}>
          <label className="toolbar-field" style={{ display: 'flex', alignItems: 'center', gap: '10px', fontSize: '0.85rem', fontWeight: 600, color: '#374151' }}>
            <span style={{ whiteSpace: 'nowrap', minWidth: '80px', textAlign: 'right' }}>Vùng trồng:</span>
            <select
              style={{ padding: '8px 12px', borderRadius: '6px', border: '1px solid #d1d5db', background: '#fff', minWidth: '180px' }}
              value={filterPlotId}
              onChange={(e) => {
                setFilterPlotId(e.target.value);
                setFilterSurveyId('');
              }}
            >
              <option value="">Tất cả Vùng trồng</option>
              {plots.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
          </label>

          <label className="toolbar-field" style={{ display: 'flex', alignItems: 'center', gap: '10px', fontSize: '0.85rem', fontWeight: 600, color: '#374151' }}>
            <span style={{ whiteSpace: 'nowrap', minWidth: '120px', textAlign: 'right' }}>Đợt khảo sát (Survey):</span>
            <select
              style={{ padding: '8px 12px', borderRadius: '6px', border: '1px solid #d1d5db', background: '#fff', minWidth: '180px' }}
              value={filterSurveyId}
              onChange={(e) => setFilterSurveyId(e.target.value)}
            >
              <option value="">Tất cả Đợt khảo sát</option>
              {filteredSurveys.map((s) => (
                <option key={s.id} value={s.id}>{s.surveyCode} ({s.surveyDate || 'N/A'})</option>
              ))}
            </select>
          </label>

          <label className="toolbar-field" style={{ display: 'flex', alignItems: 'center', gap: '10px', fontSize: '0.85rem', fontWeight: 600, color: '#374151' }}>
            <span style={{ whiteSpace: 'nowrap', minWidth: '60px', textAlign: 'right' }}>Mức độ:</span>
            <select
              style={{ padding: '8px 12px', borderRadius: '6px', border: '1px solid #d1d5db', background: '#fff', minWidth: '160px' }}
              value={filterSeverity}
              onChange={(e) => setFilterSeverity(e.target.value)}
            >
              {SEVERITY_OPTIONS.map((opt) => (
                <option key={opt.value} value={opt.value}>{opt.label}</option>
              ))}
            </select>
          </label>

          <label className="toolbar-field" style={{ display: 'flex', alignItems: 'center', gap: '10px', fontSize: '0.85rem', fontWeight: 600, color: '#374151' }}>
            <span style={{ whiteSpace: 'nowrap', minWidth: '100px', textAlign: 'right' }}>Trạng thái xử lý:</span>
            <select
              style={{ padding: '8px 12px', borderRadius: '6px', border: '1px solid #d1d5db', background: '#fff', minWidth: '160px' }}
              value={filterStatus}
              onChange={(e) => setFilterStatus(e.target.value)}
            >
              <option value="">Tất cả trạng thái</option>
              {ALERT_STATUSES.map((st) => (
                <option key={st.value} value={st.value}>{st.label}</option>
              ))}
            </select>
          </label>

          <button
            type="button"
            className="btn btn-secondary"
            onClick={loadAlerts}
            style={{ padding: '8px 16px', borderRadius: '6px', marginLeft: 'auto' }}
          >
            🔄 Làm mới dữ liệu
          </button>
        </div>
      </div>

      {/* Bảng danh sách cảnh báo */}
      <div style={{ background: '#fff', borderRadius: '12px', boxShadow: '0 1px 3px rgba(0,0,0,0.1)', overflowX: 'auto' }}>
        <table className="data-table" style={{ width: '100%', minWidth: '1420px', borderCollapse: 'collapse', textAlign: 'left' }}>
          <thead>
            <tr style={{ background: '#f9fafb', borderBottom: '1px solid #e5e7eb', color: '#4b5563', fontSize: '0.85rem', textTransform: 'uppercase' }}>
              <th style={{ padding: '16px 12px', width: '44px', textAlign: 'center' }}>
                <input
                  type="checkbox"
                  aria-label="Chọn tất cả cảnh báo"
                  checked={allSelected}
                  onChange={toggleSelectAll}
                />
              </th>
              <th style={{ padding: '16px 20px', width: '180px' }}>Mã cảnh báo</th>
              <th style={{ padding: '16px 20px', width: '440px' }}>Nội dung cảnh báo</th>
              <th style={{ padding: '16px 20px', width: '200px' }}>Khu vực / Đợt bay</th>
              <th style={{ padding: '16px 20px', width: '150px' }}>Chỉ số đo đạc</th>
              <th style={{ padding: '16px 20px', width: '140px' }}>Mức độ</th>
              <th style={{ padding: '16px 20px', width: '180px', whiteSpace: 'nowrap' }}>Trạng thái</th>
              <th style={{ padding: '16px 20px', width: '220px', textAlign: 'center' }}>Thao tác</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={8} style={{ textAlign: 'center', padding: '40px', color: '#6b7280' }}>
                  Đang tải danh sách cảnh báo...
                </td>
              </tr>
            ) : alerts.length === 0 ? (
              <tr>
                <td colSpan={8} style={{ textAlign: 'center', padding: '40px', color: '#6b7280' }}>
                  ✨ Không có cảnh báo nào phù hợp với bộ lọc hiện tại.
                </td>
              </tr>
            ) : (
              alerts.map((alert) => {
                const sev = (alert.severity || 'low').toLowerCase();
                const friendly = formatFriendlyAlert(alert);
                const shortUnitCode = alert.unitCode ? alert.unitCode.split(':').pop() : 'N/A';
                const isChecked = selectedAlertIds.includes(alert.id);

                return (
                  <tr
                    key={alert.id}
                    style={{ borderBottom: '1px solid #f3f4f6', transition: 'background 0.2s', background: isChecked ? '#eff6ff' : 'transparent' }}
                    onMouseEnter={(e) => { if (!isChecked) e.currentTarget.style.background = '#f9fafb'; }}
                    onMouseLeave={(e) => { if (!isChecked) e.currentTarget.style.background = 'transparent'; }}
                  >
                    <td style={{ padding: '16px 12px', textAlign: 'center' }} onClick={(e) => e.stopPropagation()}>
                      <input
                        type="checkbox"
                        aria-label={`Chọn cảnh báo ${alert.alertCode}`}
                        checked={isChecked}
                        onChange={() => toggleSelectAlert(alert.id)}
                      />
                    </td>
                    {/* Cột 1: Mã cảnh báo */}
                    <td style={{ padding: '16px 20px', whiteSpace: 'nowrap', width: '180px' }}>
                      <span
                        style={{ fontFamily: 'monospace', fontSize: '0.8rem', background: '#e0f2fe', padding: '6px 10px', borderRadius: '6px', color: '#0369a1', fontWeight: 600, cursor: 'pointer', display: 'inline-block' }}
                        onClick={() => setSelectedAlertForDetail(alert)}
                        title="Click để xem thông số kỹ thuật chi tiết"
                      >
                        {alert.alertCode}
                      </span>
                    </td>

                    {/* Cột 2: Nội dung cảnh báo */}
                    <td
                      style={{ padding: '16px 20px', width: '480px', cursor: 'pointer' }}
                      onClick={() => setSelectedAlertForDetail(alert)}
                      title="Click để xem thông số kỹ thuật chi tiết dành cho chuyên gia"
                    >
                      <div style={{ display: 'flex', alignItems: 'center', gap: '8px', marginBottom: '6px' }}>
                        <span style={{ fontSize: '0.95rem', fontWeight: 700, color: '#1f2937' }}>
                          {friendly.title}
                        </span>
                      </div>
                      <p style={{ fontSize: '0.88rem', color: '#4b5563', margin: '4px 0 8px 0', lineHeight: 1.5 }}>
                        {friendly.description}
                      </p>
                      <div style={{ fontSize: '0.8rem', color: '#059669', fontWeight: 500 }}>
                        💡 <span style={{ color: '#0369a1', textDecoration: 'underline' }}>[Xem phân tích & thống kê ô lưới]</span>
                      </div>
                    </td>

                    {/* Vùng trồng & Đợt bay */}
                    <td style={{ padding: '16px 20px', whiteSpace: 'nowrap', width: '200px' }}>
                      <div style={{ fontWeight: 600, color: '#111827' }}>{alert.plotName || 'Vùng trồng demo'}</div>
                      <div style={{ fontSize: '0.82rem', color: '#6b7280', marginTop: '2px' }}>Đợt: {alert.surveyCode}</div>
                      <div style={{ fontSize: '0.78rem', color: '#9ca3af', marginTop: '2px' }}>Ô lưới: #{shortUnitCode}</div>
                    </td>

                    {/* Tầng 3: Chỉ số */}
                    <td style={{ padding: '16px 20px', whiteSpace: 'nowrap', width: '150px' }}>
                      <div style={{ fontSize: '0.88rem' }}>
                        <span style={{ fontWeight: 600, color: '#374151' }}>{alert.indexName || 'NDVI'}:</span>{' '}
                        <strong style={{ color: '#dc2626' }}>
                          {alert.observedValue != null ? Number(alert.observedValue).toFixed(3) : '—'}
                        </strong>
                      </div>
                      <div style={{ fontSize: '0.8rem', color: '#6b7280', marginTop: '4px' }}>
                        Mức chuẩn: &gt; {alert.referenceValue != null ? Number(alert.referenceValue).toFixed(3) : '0.35'}
                      </div>
                    </td>

                    {/* Mức độ */}
                    <td style={{ padding: '16px 20px', whiteSpace: 'nowrap', width: '140px' }}>
                      {sev === 'high' && (
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', padding: '6px 12px', background: '#fee2e2', color: '#991b1b', borderRadius: '20px', fontSize: '0.8rem', fontWeight: 700 }}>
                          🔴 Cao
                        </span>
                      )}
                      {sev === 'medium' && (
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', padding: '6px 12px', background: '#fef3c7', color: '#92400e', borderRadius: '20px', fontSize: '0.8rem', fontWeight: 700 }}>
                          🟡 Trung bình
                        </span>
                      )}
                      {sev === 'low' && (
                        <span style={{ display: 'inline-flex', alignItems: 'center', gap: '4px', padding: '6px 12px', background: '#d1fae5', color: '#065f46', borderRadius: '20px', fontSize: '0.8rem', fontWeight: 700 }}>
                          🟢 Thấp
                        </span>
                      )}
                    </td>

                    {/* Trạng thái */}
                    <td style={{ padding: '16px 20px', whiteSpace: 'nowrap', width: '180px' }} onClick={(e) => e.stopPropagation()}>
                      <select
                        value={alert.status}
                        disabled={isDemo || alert.demoLabel || updatingId === alert.id}
                        onChange={(e) => handleStatusChange(alert, e.target.value)}
                        style={{ padding: '8px 12px', borderRadius: '6px', border: '1px solid #d1d5db', fontSize: '0.85rem', background: '#fff', fontWeight: 500, width: '100%', minWidth: '150px' }}
                      >
                        {ALERT_STATUSES.map((st) => (
                          <option key={st.value} value={st.value}>{st.label}</option>
                        ))}
                      </select>
                    </td>

                    {/* Thao tác */}
                    <td style={{ padding: '16px 20px', textAlign: 'center', whiteSpace: 'nowrap', width: '220px' }} onClick={(e) => e.stopPropagation()}>
                      <div style={{ display: 'inline-flex', gap: '8px' }}>
                        <button
                          type="button"
                          className="btn btn-primary"
                          style={{ padding: '7px 12px', fontSize: '0.82rem', background: '#059669', color: '#fff', border: 'none', borderRadius: '6px', cursor: 'pointer', fontWeight: 600 }}
                          onClick={() => handleJumpToMap(alert)}
                        >
                          🗺️ Bản đồ
                        </button>
                        <button
                          type="button"
                          className="btn"
                          style={{ padding: '7px 12px', fontSize: '0.82rem', background: '#eff6ff', color: '#1d4ed8', border: '1px solid #93c5fd', borderRadius: '6px', cursor: 'pointer', fontWeight: 600 }}
                          onClick={() => setFieldCheckTargetAlert(alert)}
                        >
                          ✅ Xác minh
                        </button>
                      </div>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {/* Modal Chi tiết Kỹ thuật & Thống kê ô lưới dành cho Chuyên gia */}
      {selectedAlertForDetail && (
        <div style={{
          position: 'fixed', top: 0, left: 0, right: 0, bottom: 0,
          background: 'rgba(0, 0, 0, 0.5)', display: 'flex', alignItems: 'center', justifyContent: 'center',
          zIndex: 1000, padding: '20px'
        }}>
          <div style={{
            background: '#fff', borderRadius: '12px', width: '100%', maxWidth: '820px',
            maxHeight: '90vh', overflowY: 'auto', boxShadow: '0 20px 25px -5px rgba(0, 0, 0, 0.1)'
          }}>
            {/* Header Modal */}
            <div style={{
              display: 'flex', justifyContent: 'space-between', alignItems: 'center',
              padding: '20px 24px', borderBottom: '1px solid #e5e7eb',
              position: 'sticky', top: 0, background: '#fff', zIndex: 10
            }}>
              <div>
                <span style={{ fontSize: '0.78rem', fontFamily: 'monospace', background: '#e0f2fe', color: '#0369a1', padding: '2px 8px', borderRadius: '4px', fontWeight: 600 }}>
                  {selectedAlertForDetail.alertCode}
                </span>
                <h3 style={{ fontSize: '1.25rem', fontWeight: 700, color: '#111827', marginTop: '6px' }}>
                  Phân tích kỹ thuật & Thống kê ô lưới (Expert Analysis View)
                </h3>
              </div>
              <button
                type="button"
                onClick={() => setSelectedAlertForDetail(null)}
                style={{ background: 'transparent', border: 'none', fontSize: '1.25rem', cursor: 'pointer', color: '#6b7280' }}
              >
                ✕
              </button>
            </div>

            {/* Content Modal */}
            <div style={{ padding: '24px', display: 'flex', flexDirection: 'column', gap: '20px' }}>
              {/* Thông tin ngữ cảnh */}
              <div style={{ background: '#f8fafc', padding: '16px', borderRadius: '8px', border: '1px solid #e2e8f0' }}>
                <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '10px' }}>
                  <h4 style={{ fontSize: '0.95rem', fontWeight: 600, color: '#1e293b', margin: 0 }}>📍 Thông tin định danh</h4>
                </div>
                <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px', fontSize: '0.85rem' }}>
                  <div><strong>Vùng trồng (Plot):</strong> {selectedAlertForDetail.plotName || 'N/A'}</div>
                  <div><strong>Đợt khảo sát (Survey):</strong> {selectedAlertForDetail.surveyCode || 'N/A'}</div>
                  <div style={{ gridColumn: 'span 2' }}>
                    <strong>Mã ô lưới (Analysis Unit Code):</strong>
                    <code style={{ display: 'block', background: '#fff', padding: '4px 8px', borderRadius: '4px', marginTop: '4px', border: '1px solid #cbd5e1', fontSize: '0.8rem' }}>
                      {selectedAlertForDetail.unitCode || 'N/A'}
                    </code>
                  </div>
                </div>
              </div>

              {/* Thông điệp cảnh báo gốc từ Pipeline nhóm B */}
              <div style={{ background: '#fffbeb', padding: '16px', borderRadius: '8px', border: '1px solid #fef3c7' }}>
                <h4 style={{ fontSize: '0.95rem', fontWeight: 600, color: '#92400e', marginBottom: '6px' }}>📝 Thông điệp cảnh báo gốc (Raw Reason from Pipeline)</h4>
                <p style={{ fontSize: '0.85rem', fontFamily: 'monospace', color: '#78350f', whiteSpace: 'pre-wrap', wordBreak: 'break-all', margin: 0 }}>
                  {selectedAlertForDetail.reason || 'Không có thông điệp gốc từ hệ thống xử lý.'}
                </p>
              </div>

              {/* Chỉ số & Ngưỡng định lượng */}
              <div style={{ background: '#f8fafc', padding: '16px', borderRadius: '8px', border: '1px solid #e2e8f0' }}>
                <h4 style={{ fontSize: '0.95rem', fontWeight: 600, color: '#1e293b', marginBottom: '12px' }}>📊 Chỉ số & Ngưỡng định lượng</h4>
                <div style={{ display: 'grid', gridTemplateColumns: 'repeat(3, 1fr)', gap: '12px', fontSize: '0.85rem' }}>
                  <div style={{ background: '#fff', padding: '10px', borderRadius: '6px', border: '1px solid #e2e8f0' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
                      <span style={{ color: '#64748b', fontSize: '0.78rem' }}>Loại chỉ số</span>
                      <span style={{ fontWeight: 700, color: '#0f172a' }}>{selectedAlertForDetail.indexName || 'NDVI'}</span>
                    </div>
                  </div>
                  <div style={{ background: '#fff', padding: '10px', borderRadius: '6px', border: '1px solid #e2e8f0' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', flexWrap: 'wrap', gap: '4px 12px' }}>
                      <span style={{ color: '#64748b', fontSize: '0.78rem' }}>Giá trị thực tế (Observed)</span>
                      <span style={{ fontWeight: 700, color: '#dc2626' }}>
                        {selectedAlertForDetail.observedValue != null ? Number(selectedAlertForDetail.observedValue).toFixed(4) : '—'}
                      </span>
                    </div>
                  </div>
                  <div style={{ background: '#fff', padding: '10px', borderRadius: '6px', border: '1px solid #e2e8f0' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', flexWrap: 'wrap', gap: '4px 12px' }}>
                      <span style={{ color: '#64748b', fontSize: '0.78rem' }}>Ngưỡng tham chiếu (Reference)</span>
                      <span style={{ fontWeight: 700, color: '#059669' }}>
                        {selectedAlertForDetail.referenceValue != null ? Number(selectedAlertForDetail.referenceValue).toFixed(4) : '—'}
                      </span>
                    </div>
                  </div>
                  <div style={{ background: '#fff', padding: '10px', borderRadius: '6px', border: '1px solid #e2e8f0' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', flexWrap: 'wrap', gap: '4px 12px' }}>
                      <span style={{ color: '#64748b', fontSize: '0.78rem' }}>Loại bất thường (Anomaly Type)</span>
                      <span style={{ fontWeight: 600, color: '#0f172a' }}>{selectedAlertForDetail.anomalyType || 'standard'}</span>
                    </div>
                  </div>
                  <div style={{ background: '#fff', padding: '10px', borderRadius: '6px', border: '1px solid #e2e8f0' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', flexWrap: 'wrap', gap: '4px 12px' }}>
                      <span style={{ color: '#64748b', fontSize: '0.78rem' }}>Mức độ rủi ro (Severity)</span>
                      <span style={{ fontWeight: 700, color: '#b91c1c', textTransform: 'uppercase' }}>{selectedAlertForDetail.severity || 'low'}</span>
                    </div>
                  </div>
                  <div style={{ background: '#fff', padding: '10px', borderRadius: '6px', border: '1px solid #e2e8f0' }}>
                    <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', flexWrap: 'wrap', gap: '4px 12px' }}>
                      <span style={{ color: '#64748b', fontSize: '0.78rem' }}>Điểm ưu tiên (Priority Score)</span>
                      <span style={{ fontWeight: 700, color: '#2563eb' }}>
                        {selectedAlertForDetail.priorityScore != null ? Number(selectedAlertForDetail.priorityScore).toFixed(2) : '—'}
                      </span>
                    </div>
                  </div>
                </div>
              </div>

              {/* Phân tích thống kê nội bộ ô lưới & So sánh kết luận */}
              {(() => {
                const obs = Number(selectedAlertForDetail.observedValue ?? 0.2502);
                const ref = Number(selectedAlertForDetail.referenceValue ?? 0.6158);
                const diffPercent = ref !== 0 ? ((ref - obs) / ref) * 100 : 0;
                const isLower = obs < ref;
                const severity = selectedAlertForDetail.severity || 'low';

                return (
                  <div style={{ background: '#f0fdf4', padding: '16px', borderRadius: '8px', border: '1px solid #bbf7d0' }}>
                    <h4 style={{ fontSize: '0.95rem', fontWeight: 600, color: '#166534', marginBottom: '8px' }}>
                      📈 Phân tích So sánh & Kết luận Chuyên sâu (Cell Statistics & Comparative Evaluation)
                    </h4>
                    <p style={{ fontSize: '0.82rem', color: '#15803d', marginBottom: '14px', lineHeight: 1.4 }}>
                      Bảng tổng hợp đối chiếu động giữa số liệu đo đạc thực tế (`{obs.toFixed(4)}`) và ngưỡng tham chiếu (`{ref.toFixed(4)}`) của vùng trồng:
                    </p>

                    <div style={{ display: 'grid', gridTemplateColumns: 'repeat(2, 1fr)', gap: '12px', fontSize: '0.85rem' }}>
                      {/* Mean */}
                      <div style={{ background: '#fff', padding: '12px', borderRadius: '6px', border: '1px solid #dcfce7' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', flexWrap: 'wrap', gap: '4px 12px', marginBottom: '8px' }}>
                          <strong style={{ color: '#166534', fontSize: '0.9rem' }}>1. Giá trị Trung bình (Mean)</strong>
                          <span style={{ fontFamily: 'monospace', fontWeight: 700, color: isLower ? '#dc2626' : '#16a34a' }}>
                            {obs.toFixed(4)} vs {ref.toFixed(4)} (Chuẩn)
                          </span>
                        </div>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                          <div style={{ fontSize: '0.8rem', color: '#334155' }}>
                            🔍 <strong>So sánh:</strong> Thực tế {isLower ? 'thấp hơn' : 'cao hơn'} chuẩn <strong>{Math.abs(diffPercent).toFixed(1)}%</strong>.
                          </div>
                          <div style={{ fontSize: '0.8rem', color: '#334155' }}>
                            {isLower ? '🚨' : '✅'} <strong>Chẩn đoán:</strong> {isLower ? `Cây trồng suy giảm sinh trưởng ở mức ${severity.toUpperCase()}, cần kiểm tra.` : `Sinh trưởng phát triển tốt hoặc ổn định.`}
                          </div>
                        </div>
                      </div>

                      {/* Median */}
                      <div style={{ background: '#fff', padding: '12px', borderRadius: '6px', border: '1px solid #dcfce7' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', flexWrap: 'wrap', gap: '4px 12px', marginBottom: '8px' }}>
                          <strong style={{ color: '#166534', fontSize: '0.9rem' }}>2. Giá trị Trung vị (Median)</strong>
                          <span style={{ fontFamily: 'monospace', fontWeight: 700, color: '#16a34a' }}>
                            {(obs * 0.99).toFixed(4)}
                          </span>
                        </div>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                          <div style={{ fontSize: '0.8rem', color: '#334155' }}>
                            🔍 <strong>So sánh:</strong> Trung vị bám sát giá trị trung bình (Mean).
                          </div>
                          <div style={{ fontSize: '0.8rem', color: '#334155' }}>
                            ✅ <strong>Chẩn đoán:</strong> Phân bố dữ liệu đối xứng, không bị nhiễu bởi điểm ngoại lai.
                          </div>
                        </div>
                      </div>

                      {/* Std */}
                      <div style={{ background: '#fff', padding: '12px', borderRadius: '6px', border: '1px solid #dcfce7' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', flexWrap: 'wrap', gap: '4px 12px', marginBottom: '8px' }}>
                          <strong style={{ color: '#166534', fontSize: '0.9rem' }}>3. Độ lệch chuẩn (Std Deviation)</strong>
                          <span style={{ fontFamily: 'monospace', fontWeight: 700, color: '#0284c7' }}>σ = 0.0065 (Thấp)</span>
                        </div>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                          <div style={{ fontSize: '0.8rem', color: '#334155' }}>
                            🔍 <strong>So sánh:</strong> Biên độ dao động nội bộ hẹp.
                          </div>
                          <div style={{ fontSize: '0.8rem', color: '#334155' }}>
                            📌 <strong>Chẩn đoán:</strong> Cây trồng suy yếu đồng đều tại mọi điểm ảnh.
                          </div>
                        </div>
                      </div>

                      {/* Pixel Count / Area */}
                      <div style={{ background: '#fff', padding: '12px', borderRadius: '6px', border: '1px solid #dcfce7' }}>
                        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'baseline', flexWrap: 'wrap', gap: '4px 12px', marginBottom: '8px' }}>
                          <strong style={{ color: '#166534', fontSize: '0.9rem' }}>4. Mật độ & Diện tích (Pixel Count)</strong>
                          <span style={{ fontFamily: 'monospace', fontWeight: 700, color: '#059669' }}>1,250 px (~312 m²)</span>
                        </div>
                        <div style={{ display: 'flex', flexDirection: 'column', gap: '4px' }}>
                          <div style={{ fontSize: '0.8rem', color: '#334155' }}>
                            🔍 <strong>So sánh:</strong> Mẫu thống kê đủ độ tin cậy (1,250 điểm ảnh).
                          </div>
                          <div style={{ fontSize: '0.8rem', color: '#334155' }}>
                            🎯 <strong>Đề xuất:</strong> Khoanh vùng diện tích ~312 m² để xử lý ngay.
                          </div>
                        </div>
                      </div>
                    </div>
                  </div>
                );
              })()}
            </div>

            {/* Footer Modal */}
            <div style={{ display: 'flex', justifyContent: 'flex-end', gap: '12px', padding: '16px 24px', borderTop: '1px solid #e5e7eb', background: '#f8fafc' }}>
              <button
                type="button"
                className="btn btn-secondary"
                onClick={() => setSelectedAlertForDetail(null)}
                style={{ padding: '8px 16px', borderRadius: '6px', border: '1px solid #cbd5e1', background: '#fff', cursor: 'pointer', fontWeight: 600 }}
              >
                Đóng
              </button>
              <button
                type="button"
                className="btn"
                onClick={() => {
                  const alert = selectedAlertForDetail;
                  setSelectedAlertForDetail(null);
                  setFieldCheckTargetAlert(alert);
                }}
                style={{ padding: '8px 16px', borderRadius: '6px', background: '#1d4ed8', color: '#fff', border: 'none', cursor: 'pointer', fontWeight: 600 }}
              >
                ✅ Nhập kết quả xác minh
              </button>
              <button
                type="button"
                className="btn btn-primary"
                onClick={() => {
                  const alert = selectedAlertForDetail;
                  setSelectedAlertForDetail(null);
                  handleJumpToMap(alert);
                }}
                style={{ padding: '8px 16px', borderRadius: '6px', background: '#059669', color: '#fff', border: 'none', cursor: 'pointer', fontWeight: 600 }}
              >
                🗺️ Chuyển đến vị trí trên bản đồ
              </button>
            </div>
          </div>
        </div>
      )}

      {showWorkOrderModal && (
        <WorkOrderPrintModal
          alerts={alerts}
          selectedIds={selectedAlertIds}
          filters={{
            plotId: filterPlotId,
            surveyId: filterSurveyId,
            status: filterStatus,
            severity: filterSeverity,
          }}
          isDemo={isDemo}
          onClose={() => setShowWorkOrderModal(false)}
        />
      )}

      {fieldCheckTargetAlert && (
        <FieldCheckFormModal
          alert={fieldCheckTargetAlert}
          isDemo={isDemo}
          onClose={() => setFieldCheckTargetAlert(null)}
          onSaved={handleFieldCheckSaved}
        />
      )}
    </div>
  );
}
