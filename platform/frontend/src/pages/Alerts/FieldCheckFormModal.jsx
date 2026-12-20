import { useState } from 'react';
import {
  FIELD_CHECK_CONCLUSIONS,
  fieldCheckService,
} from '../../services/fieldCheckService';

function toLocalDateTimeInput(date = new Date()) {
  const pad = (n) => String(n).padStart(2, '0');
  return `${date.getFullYear()}-${pad(date.getMonth() + 1)}-${pad(date.getDate())}T${pad(date.getHours())}:${pad(date.getMinutes())}`;
}

export default function FieldCheckFormModal({ alert, isDemo = false, onClose, onSaved }) {
  const [inspector, setInspector] = useState('');
  const [checkedAt, setCheckedAt] = useState(toLocalDateTimeInput());
  const [conclusion, setConclusion] = useState('WATER_STRESS');
  const [notes, setNotes] = useState('');
  const [latitude, setLatitude] = useState(
    alert?.center?.[0] != null ? String(Number(alert.center[0]).toFixed(6)) : ''
  );
  const [longitude, setLongitude] = useState(
    alert?.center?.[1] != null ? String(Number(alert.center[1]).toFixed(6)) : ''
  );
  const [markAlertVerified, setMarkAlertVerified] = useState(true);
  const [imageFile, setImageFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [gpsLoading, setGpsLoading] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const handleImageChange = (e) => {
    const file = e.target.files?.[0] || null;
    if (!file) {
      setImageFile(null);
      setPreviewUrl(null);
      return;
    }
    if (file.size > 10 * 1024 * 1024) {
      setErrorMsg('Ảnh vượt quá giới hạn tối đa 10MB.');
      return;
    }
    setErrorMsg('');
    setImageFile(file);
    setPreviewUrl(URL.createObjectURL(file));
  };

  const handleGetCurrentGps = () => {
    if (!navigator.geolocation) {
      setErrorMsg('Trình duyệt không hỗ trợ định vị GPS.');
      return;
    }
    setGpsLoading(true);
    setErrorMsg('');
    navigator.geolocation.getCurrentPosition(
      (pos) => {
        setLatitude(pos.coords.latitude.toFixed(6));
        setLongitude(pos.coords.longitude.toFixed(6));
        setGpsLoading(false);
      },
      () => {
        setErrorMsg('Không thể lấy tọa độ GPS hiện tại. Vui lòng kiểm tra quyền vị trí.');
        setGpsLoading(false);
      },
      { enableHighAccuracy: true, timeout: 8000 }
    );
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (isDemo || alert?.demoLabel) {
      setErrorMsg('Đang ở chế độ DEMO (chưa kết nối Backend). Hãy bật Backend để lưu kết quả xác minh.');
      return;
    }
    if (!inspector.trim()) {
      setErrorMsg('Vui lòng nhập tên người kiểm tra.');
      return;
    }
    const latVal = latitude.trim() === '' ? null : Number(latitude);
    const lonVal = longitude.trim() === '' ? null : Number(longitude);
    if ((latVal === null) !== (lonVal === null)) {
      setErrorMsg('Vui lòng nhập đầy đủ cả Vĩ độ (Lat) và Kinh độ (Lon), hoặc để trống cả hai.');
      return;
    }
    if (latVal !== null && (Number.isNaN(latVal) || Number.isNaN(lonVal))) {
      setErrorMsg('Tọa độ GPS không hợp lệ.');
      return;
    }

    setSubmitting(true);
    setErrorMsg('');
    try {
      const payload = {
        alertId: alert.id,
        inspector: inspector.trim(),
        checkedAt: checkedAt ? new Date(checkedAt).toISOString() : new Date().toISOString(),
        conclusion,
        notes: notes.trim() || null,
        latitude: latVal,
        longitude: lonVal,
        markAlertVerified,
      };
      const saved = await fieldCheckService.create(payload, imageFile);
      onSaved?.(saved);
      onClose();
    } catch (err) {
      setErrorMsg(err.message || 'Không thể lưu kết quả xác minh thực địa.');
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <div style={{
      position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.5)',
      display: 'flex', alignItems: 'center', justifyContent: 'center',
      zIndex: 1100, padding: '20px',
    }}>
      <form
        onSubmit={handleSubmit}
        style={{
          background: '#fff', borderRadius: '12px', width: '100%', maxWidth: '640px',
          maxHeight: '92vh', display: 'flex', flexDirection: 'column',
          boxShadow: '0 20px 25px -5px rgba(0,0,0,0.15)', overflow: 'hidden',
        }}
      >
        {/* Header */}
        <div style={{
          display: 'flex', justifyContent: 'space-between', alignItems: 'center',
          padding: '16px 24px', borderBottom: '1px solid #e5e7eb',
        }}>
          <div>
            <span style={{ fontSize: '0.76rem', fontFamily: 'monospace', background: '#e0f2fe', color: '#0369a1', padding: '2px 8px', borderRadius: '4px', fontWeight: 600 }}>
              {alert.alertCode}
            </span>
            <h3 style={{ margin: '6px 0 0', fontSize: '1.15rem', color: '#111827' }}>
              Nhập kết quả xác minh thực địa
            </h3>
          </div>
          <button
            type="button"
            onClick={onClose}
            style={{ background: 'transparent', border: 'none', fontSize: '1.25rem', cursor: 'pointer', color: '#6b7280' }}
          >
            ✕
          </button>
        </div>

        {/* Body */}
        <div style={{ padding: '20px 24px', overflowY: 'auto', display: 'flex', flexDirection: 'column', gap: '14px' }}>
          <div style={{ background: '#f8fafc', padding: '10px 14px', borderRadius: '8px', border: '1px solid #e2e8f0', fontSize: '0.84rem' }}>
            <div><strong>Vùng trồng:</strong> {alert.plotName} · <strong>Đợt:</strong> {alert.surveyCode}</div>
            <div><strong>Ô lưới:</strong> <code>{alert.unitCode}</code> · <strong>{alert.indexName}:</strong> {alert.observedValue != null ? Number(alert.observedValue).toFixed(3) : '—'}</div>
          </div>

          {errorMsg && (
            <div style={{ padding: '10px 12px', background: '#fee2e2', border: '1px solid #dc2626', color: '#991b1b', borderRadius: '6px', fontSize: '0.85rem' }}>
              {errorMsg}
            </div>
          )}

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
            <label style={{ display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '0.85rem', fontWeight: 600 }}>
              <span>Người kiểm tra <span style={{ color: '#dc2626' }}>*</span></span>
              <input
                type="text"
                required
                value={inspector}
                onChange={(e) => setInspector(e.target.value)}
                placeholder="VD: Nguyễn Văn A"
                style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid #cbd5e1' }}
              />
            </label>

            <label style={{ display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '0.85rem', fontWeight: 600 }}>
              <span>Thời gian kiểm tra <span style={{ color: '#dc2626' }}>*</span></span>
              <input
                type="datetime-local"
                required
                value={checkedAt}
                onChange={(e) => setCheckedAt(e.target.value)}
                style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid #cbd5e1' }}
              />
            </label>
          </div>

          <label style={{ display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '0.85rem', fontWeight: 600 }}>
            <span>Kết luận thực địa <span style={{ color: '#dc2626' }}>*</span></span>
            <select
              value={conclusion}
              onChange={(e) => setConclusion(e.target.value)}
              style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid #cbd5e1', background: '#fff' }}
            >
              {FIELD_CHECK_CONCLUSIONS.map((c) => (
                <option key={c.value} value={c.value}>{c.label}</option>
              ))}
            </select>
          </label>

          <div>
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '4px' }}>
              <span style={{ fontSize: '0.85rem', fontWeight: 600 }}>Tọa độ GPS thực tế (WGS84)</span>
              <button
                type="button"
                onClick={handleGetCurrentGps}
                disabled={gpsLoading}
                style={{ padding: '4px 10px', fontSize: '0.78rem', borderRadius: '5px', border: '1px solid #0284c7', background: '#f0f9ff', color: '#0369a1', cursor: 'pointer', fontWeight: 600 }}
              >
                {gpsLoading ? 'Đang lấy GPS...' : '📍 Lấy GPS hiện tại'}
              </button>
            </div>
            <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px' }}>
              <input
                type="text"
                value={latitude}
                onChange={(e) => setLatitude(e.target.value)}
                placeholder="Vĩ độ (VD: 10.851200)"
                style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid #cbd5e1', fontFamily: 'monospace' }}
              />
              <input
                type="text"
                value={longitude}
                onChange={(e) => setLongitude(e.target.value)}
                placeholder="Kinh độ (VD: 106.772300)"
                style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid #cbd5e1', fontFamily: 'monospace' }}
              />
            </div>
          </div>

          <label style={{ display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '0.85rem', fontWeight: 600 }}>
            <span>Ghi chú hiện trạng</span>
            <textarea
              rows={3}
              value={notes}
              onChange={(e) => setNotes(e.target.value)}
              placeholder="Mô tả chi tiết tình trạng lá, đất, sâu bệnh hoặc đề xuất xử lý..."
              style={{ padding: '8px 10px', borderRadius: '6px', border: '1px solid #cbd5e1', resize: 'vertical' }}
            />
          </label>

          <div style={{ display: 'flex', flexDirection: 'column', gap: '6px', fontSize: '0.85rem', fontWeight: 600 }}>
            <span>Ảnh minh chứng thực địa (.jpg, .png, .webp — tối đa 10MB)</span>
            <input type="file" accept="image/jpeg,image/png,image/webp" onChange={handleImageChange} />
            {previewUrl && (
              <img
                src={previewUrl}
                alt="Xem trước ảnh minh chứng"
                style={{ maxHeight: '180px', width: 'fit-content', borderRadius: '8px', border: '1px solid #e2e8f0', marginTop: '4px' }}
              />
            )}
          </div>

          <label style={{ display: 'flex', alignItems: 'center', gap: '8px', fontSize: '0.86rem', cursor: 'pointer' }}>
            <input
              type="checkbox"
              checked={markAlertVerified}
              onChange={(e) => setMarkAlertVerified(e.target.checked)}
            />
            <span>Tự động chuyển trạng thái cảnh báo sang <strong>Đã xác thực (VERIFIED)</strong></span>
          </label>
        </div>

        {/* Footer */}
        <div style={{
          display: 'flex', justifyContent: 'flex-end', gap: '10px',
          padding: '14px 24px', borderTop: '1px solid #e5e7eb', background: '#f8fafc',
        }}>
          <button
            type="button"
            onClick={onClose}
            style={{ padding: '8px 16px', borderRadius: '6px', border: '1px solid #cbd5e1', background: '#fff', cursor: 'pointer', fontWeight: 600 }}
          >
            Hủy
          </button>
          <button
            type="submit"
            disabled={submitting}
            style={{ padding: '8px 18px', borderRadius: '6px', border: 'none', background: '#059669', color: '#fff', cursor: 'pointer', fontWeight: 600 }}
          >
            {submitting ? 'Đang lưu...' : '💾 Lưu kết quả xác minh'}
          </button>
        </div>
      </form>
    </div>
  );
}
