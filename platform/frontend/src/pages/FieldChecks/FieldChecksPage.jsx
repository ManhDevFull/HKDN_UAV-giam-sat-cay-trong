import { useEffect, useState } from 'react';
import { useNavigate } from 'react-router-dom';
import {
  CONCLUSION_LABEL_MAP,
  FIELD_CHECK_CONCLUSIONS,
  fieldCheckService,
} from '../../services/fieldCheckService';
import { plotService } from '../../services/plotService';
import { surveyService } from '../../services/surveyService';

export default function FieldChecksPage() {
  const navigate = useNavigate();
  const [plots, setPlots] = useState([]);
  const [surveys, setSurveys] = useState([]);
  const [items, setItems] = useState([]);
  const [total, setTotal] = useState(0);
  const [loading, setLoading] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const [filterPlotId, setFilterPlotId] = useState('');
  const [filterSurveyId, setFilterSurveyId] = useState('');
  const [filterConclusion, setFilterConclusion] = useState('');
  const [lightboxImage, setLightboxImage] = useState(null);

  useEffect(() => {
    plotService.list({ size: 50 }).then((res) => setPlots(res.items || []));
    surveyService.list({ size: 50 }).then((res) => setSurveys(res.items || []));
  }, []);

  const loadFieldChecks = async () => {
    setLoading(true);
    setErrorMsg('');
    try {
      const res = await fieldCheckService.list({
        plotId: filterPlotId,
        surveyId: filterSurveyId,
        conclusion: filterConclusion,
        size: 50,
      });
      setItems(res.items || []);
      setTotal(res.total || 0);
    } catch (err) {
      setErrorMsg(err.message || 'Không thể tải lịch sử xác minh thực địa.');
      setItems([]);
      setTotal(0);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    loadFieldChecks();
  }, [filterPlotId, filterSurveyId, filterConclusion]);

  const filteredSurveys = filterPlotId
    ? surveys.filter((s) => s.plotId === filterPlotId)
    : surveys;

  return (
    <div style={{ padding: '24px', maxWidth: '1400px', margin: '0 auto' }}>
      <div className="page-header" style={{
        display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '20px', flexWrap: 'wrap', gap: '12px',
      }}>
        <div>
          <h2 style={{ fontSize: '1.5rem', fontWeight: 700, color: '#111827', margin: 0 }}>
            Lịch sử xác minh thực địa ({total})
          </h2>
          <p style={{ color: '#6b7280', fontSize: '0.9rem', marginTop: '4px', marginBottom: 0 }}>
            Tổng hợp các biên bản kiểm tra hiện trường, kết luận thực tế, tọa độ GPS và ảnh minh chứng.
          </p>
        </div>
        <button
          type="button"
          onClick={() => navigate('/alerts')}
          style={{ padding: '9px 16px', borderRadius: '8px', background: '#059669', color: '#fff', border: 'none', cursor: 'pointer', fontWeight: 600 }}
        >
          ← Quay lại Danh sách cảnh báo
        </button>
      </div>

      {errorMsg && (
        <div style={{ padding: '12px 16px', background: '#fee2e2', border: '1px solid #dc2626', color: '#991b1b', borderRadius: '8px', marginBottom: '16px' }}>
          {errorMsg}
        </div>
      )}

      {/* Filters */}
      <div className="card" style={{ padding: '16px', background: '#fff', borderRadius: '12px', boxShadow: '0 1px 3px rgba(0,0,0,0.1)', marginBottom: '20px' }}>
        <div style={{ display: 'flex', flexWrap: 'wrap', alignItems: 'center', gap: '16px' }}>
          <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '0.85rem', fontWeight: 600 }}>
            <span>Vùng trồng:</span>
            <select
              value={filterPlotId}
              onChange={(e) => {
                setFilterPlotId(e.target.value);
                setFilterSurveyId('');
              }}
              style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid #d1d5db', background: '#fff' }}
            >
              <option value="">Tất cả Vùng trồng</option>
              {plots.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
              ))}
            </select>
          </label>

          <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '0.85rem', fontWeight: 600 }}>
            <span>Đợt khảo sát:</span>
            <select
              value={filterSurveyId}
              onChange={(e) => setFilterSurveyId(e.target.value)}
              style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid #d1d5db', background: '#fff' }}
            >
              <option value="">Tất cả Đợt khảo sát</option>
              {filteredSurveys.map((s) => (
                <option key={s.id} value={s.id}>{s.surveyCode}</option>
              ))}
            </select>
          </label>

          <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '0.85rem', fontWeight: 600 }}>
            <span>Kết luận:</span>
            <select
              value={filterConclusion}
              onChange={(e) => setFilterConclusion(e.target.value)}
              style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid #d1d5db', background: '#fff' }}
            >
              <option value="">Tất cả kết luận</option>
              {FIELD_CHECK_CONCLUSIONS.map((c) => (
                <option key={c.value} value={c.value}>{c.label}</option>
              ))}
            </select>
          </label>

          <button
            type="button"
            onClick={loadFieldChecks}
            style={{ padding: '8px 14px', borderRadius: '6px', border: '1px solid #cbd5e1', background: '#fff', cursor: 'pointer', marginLeft: 'auto', fontWeight: 600 }}
          >
            🔄 Làm mới
          </button>
        </div>
      </div>

      {/* Table */}
      <div style={{ background: '#fff', borderRadius: '12px', boxShadow: '0 1px 3px rgba(0,0,0,0.1)', overflowX: 'auto' }}>
        <table className="data-table" style={{ width: '100%', minWidth: '1050px', borderCollapse: 'collapse', textAlign: 'left' }}>
          <thead>
            <tr style={{ background: '#f9fafb', borderBottom: '1px solid #e5e7eb', color: '#4b5563', fontSize: '0.82rem', textTransform: 'uppercase' }}>
              <th style={{ padding: '14px 16px' }}>Cảnh báo</th>
              <th style={{ padding: '14px 16px' }}>Vùng / Đợt / Ô lưới</th>
              <th style={{ padding: '14px 16px' }}>Người kiểm tra &amp; Thời gian</th>
              <th style={{ padding: '14px 16px' }}>Kết luận thực địa</th>
              <th style={{ padding: '14px 16px' }}>Tọa độ GPS</th>
              <th style={{ padding: '14px 16px' }}>Ghi chú</th>
              <th style={{ padding: '14px 16px', textAlign: 'center' }}>Ảnh minh chứng</th>
            </tr>
          </thead>
          <tbody>
            {loading ? (
              <tr>
                <td colSpan={7} style={{ textAlign: 'center', padding: '36px', color: '#6b7280' }}>
                  Đang tải dữ liệu xác minh thực địa...
                </td>
              </tr>
            ) : items.length === 0 ? (
              <tr>
                <td colSpan={7} style={{ textAlign: 'center', padding: '36px', color: '#6b7280' }}>
                  Chưa có kết quả xác minh thực địa nào. Hãy vào trang <strong>Danh sách cảnh báo</strong> và bấm <strong>✅ Xác minh</strong> để nhập kết quả.
                </td>
              </tr>
            ) : (
              items.map((fc) => {
                const conclusionMeta = CONCLUSION_LABEL_MAP[fc.conclusion] || {
                  label: fc.conclusion,
                  color: '#6b7280',
                };
                const imgUrl = fc.imageUrl ? fieldCheckService.getImageUrl(fc.imageUrl) : null;

                return (
                  <tr key={fc.id} style={{ borderBottom: '1px solid #f3f4f6' }}>
                    <td style={{ padding: '14px 16px', whiteSpace: 'nowrap' }}>
                      <span style={{ fontFamily: 'monospace', fontSize: '0.8rem', background: '#e0f2fe', color: '#0369a1', padding: '4px 8px', borderRadius: '6px', fontWeight: 600 }}>
                        {fc.alertCode}
                      </span>
                      <div style={{ fontSize: '0.75rem', color: '#6b7280', marginTop: '4px' }}>
                        Trạng thái: <strong>{fc.alertStatus}</strong>
                      </div>
                    </td>
                    <td style={{ padding: '14px 16px' }}>
                      <div style={{ fontWeight: 600 }}>{fc.plotName}</div>
                      <div style={{ fontSize: '0.82rem', color: '#4b5563' }}>{fc.surveyCode}</div>
                      <div style={{ fontSize: '0.76rem', color: '#9ca3af' }}>{fc.unitCode}</div>
                    </td>
                    <td style={{ padding: '14px 16px' }}>
                      <div style={{ fontWeight: 600 }}>{fc.inspector}</div>
                      <div style={{ fontSize: '0.8rem', color: '#6b7280' }}>
                        {fc.checkedAt ? new Date(fc.checkedAt).toLocaleString('vi-VN') : '—'}
                      </div>
                    </td>
                    <td style={{ padding: '14px 16px' }}>
                      <span style={{
                        display: 'inline-block', padding: '4px 10px', borderRadius: '999px',
                        fontSize: '0.78rem', fontWeight: 700,
                        background: `${conclusionMeta.color}1a`,
                        color: conclusionMeta.color,
                      }}>
                        {conclusionMeta.label}
                      </span>
                    </td>
                    <td style={{ padding: '14px 16px', fontFamily: 'monospace', fontSize: '0.8rem' }}>
                      {fc.latitude != null && fc.longitude != null ? (
                        <div>
                          {fc.latitude.toFixed(5)}, {fc.longitude.toFixed(5)}
                        </div>
                      ) : (
                        <span style={{ color: '#9ca3af' }}>—</span>
                      )}
                    </td>
                    <td style={{ padding: '14px 16px', maxWidth: '260px', fontSize: '0.85rem', color: '#374151' }}>
                      {fc.notes || <span style={{ color: '#9ca3af' }}>Không có ghi chú</span>}
                    </td>
                    <td style={{ padding: '14px 16px', textAlign: 'center' }}>
                      {imgUrl ? (
                        <img
                          src={imgUrl}
                          alt={`Minh chứng ${fc.alertCode}`}
                          onClick={() => setLightboxImage({ url: imgUrl, title: `${fc.alertCode} — ${fc.inspector}` })}
                          style={{ width: '56px', height: '56px', objectFit: 'cover', borderRadius: '6px', cursor: 'pointer', border: '1px solid #d1d5db' }}
                        />
                      ) : (
                        <span style={{ fontSize: '0.78rem', color: '#9ca3af' }}>Chưa có ảnh</span>
                      )}
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>

      {/* Lightbox */}
      {lightboxImage && (
        <div
          onClick={() => setLightboxImage(null)}
          style={{
            position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.75)',
            display: 'flex', flexDirection: 'column', alignItems: 'center', justifyContent: 'center',
            zIndex: 1200, padding: '24px', cursor: 'zoom-out',
          }}
        >
          <div style={{ color: '#fff', fontWeight: 600, marginBottom: '12px' }}>{lightboxImage.title}</div>
          <img
            src={lightboxImage.url}
            alt={lightboxImage.title}
            style={{ maxWidth: '90vw', maxHeight: '80vh', borderRadius: '8px', boxShadow: '0 25px 50px -12px rgba(0,0,0,0.5)' }}
          />
        </div>
      )}
    </div>
  );
}
