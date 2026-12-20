import { useState } from 'react';
import { fieldCheckService } from '../../services/fieldCheckService';

export default function WorkOrderPrintModal({
  alerts,
  selectedIds = [],
  filters = {},
  isDemo = false,
  onClose,
}) {
  const [assignee, setAssignee] = useState('');
  const [dueDate, setDueDate] = useState('');
  const [note, setNote] = useState('');
  const [exporting, setExporting] = useState(false);
  const [errorMsg, setErrorMsg] = useState('');

  const targetAlerts =
    selectedIds.length > 0
      ? alerts.filter((a) => selectedIds.includes(a.id))
      : alerts;

  const handleExportFile = async (format) => {
    if (isDemo) {
      setErrorMsg('Đang ở chế độ DEMO (chưa kết nối Backend). Vui lòng dùng nút "In / Lưu PDF" hoặc bật Backend để xuất Excel/CSV.');
      return;
    }
    setExporting(true);
    setErrorMsg('');
    try {
      await fieldCheckService.exportWorkOrder({
        format,
        alertIds: selectedIds,
        surveyId: filters.surveyId || '',
        plotId: filters.plotId || '',
        status: filters.status || '',
        severity: filters.severity || '',
        assignee,
        note,
      });
    } catch (err) {
      setErrorMsg(err.message || `Không thể xuất phiếu giao việc (${format.toUpperCase()}).`);
    } finally {
      setExporting(false);
    }
  };

  const handlePrint = () => {
    const printContents = document.getElementById('work-order-printable-area');
    if (!printContents) {
      window.print();
      return;
    }
    const win = window.open('', '_blank', 'width=1024,height=768');
    if (!win) {
      window.print();
      return;
    }
    win.document.write(`
      <!DOCTYPE html>
      <html lang="vi">
      <head>
        <meta charset="UTF-8" />
        <title>Phiếu giao việc xác minh thực địa - AgriScan</title>
        <style>
          body { font-family: 'Times New Roman', Arial, sans-serif; color: #111827; padding: 20px; font-size: 13px; }
          h2 { text-align: center; margin: 0 0 6px 0; text-transform: uppercase; font-size: 18px; }
          .subtitle { text-align: center; color: #4b5563; margin-bottom: 16px; }
          .meta-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 6px 20px; margin-bottom: 14px; border: 1px solid #d1d5db; padding: 10px 12px; }
          table { width: 100%; border-collapse: collapse; margin-top: 10px; font-size: 12px; }
          th, td { border: 1px solid #374151; padding: 6px 8px; text-align: left; vertical-align: top; }
          th { background: #e5e7eb; font-weight: bold; }
          .signatures { display: grid; grid-template-columns: 1fr 1fr; gap: 40px; margin-top: 32px; text-align: center; }
          .sig-space { height: 64px; }
          @media print { @page { size: A4 landscape; margin: 12mm; } }
        </style>
      </head>
      <body>${printContents.innerHTML}</body>
      </html>
    `);
    win.document.close();
    win.focus();
    setTimeout(() => {
      win.print();
      win.close();
    }, 250);
  };

  return (
    <div style={{
      position: 'fixed', inset: 0, background: 'rgba(0,0,0,0.5)',
      display: 'flex', alignItems: 'center', justifyContent: 'center',
      zIndex: 1100, padding: '20px',
    }}>
      <div style={{
        background: '#fff', borderRadius: '12px', width: '100%', maxWidth: '1000px',
        maxHeight: '92vh', display: 'flex', flexDirection: 'column',
        boxShadow: '0 20px 25px -5px rgba(0,0,0,0.15)', overflow: 'hidden',
      }}>
        {/* Modal Header */}
        <div style={{
          display: 'flex', justifyContent: 'space-between', alignItems: 'center',
          padding: '16px 24px', borderBottom: '1px solid #e5e7eb',
        }}>
          <div>
            <h3 style={{ margin: 0, fontSize: '1.2rem', color: '#111827' }}>
              📋 Xuất phiếu giao việc xác minh thực địa ({targetAlerts.length} điểm)
            </h3>
            <p style={{ margin: '4px 0 0', fontSize: '0.84rem', color: '#6b7280' }}>
              {selectedIds.length > 0
                ? `Đang chọn ${selectedIds.length} cảnh báo từ bảng.`
                : 'Xuất toàn bộ cảnh báo đang hiển thị theo bộ lọc hiện tại.'}
            </p>
          </div>
          <button
            type="button"
            onClick={onClose}
            style={{ background: 'transparent', border: 'none', fontSize: '1.25rem', cursor: 'pointer', color: '#6b7280' }}
          >
            ✕
          </button>
        </div>

        {/* Inputs */}
        <div style={{ padding: '14px 24px', background: '#f8fafc', borderBottom: '1px solid #e5e7eb' }}>
          <div style={{ display: 'grid', gridTemplateColumns: '1fr 180px 1.2fr', gap: '12px' }}>
            <label style={{ display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '0.82rem', fontWeight: 600 }}>
              <span>Người phụ trách kiểm tra:</span>
              <input
                type="text"
                value={assignee}
                onChange={(e) => setAssignee(e.target.value)}
                placeholder="VD: Nguyễn Văn A (Tổ kỹ thuật 1)"
                style={{ padding: '7px 10px', borderRadius: '6px', border: '1px solid #cbd5e1', fontSize: '0.88rem' }}
              />
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '0.82rem', fontWeight: 600 }}>
              <span>Hạn hoàn thành:</span>
              <input
                type="date"
                value={dueDate}
                onChange={(e) => setDueDate(e.target.value)}
                style={{ padding: '7px 10px', borderRadius: '6px', border: '1px solid #cbd5e1', fontSize: '0.88rem' }}
              />
            </label>
            <label style={{ display: 'flex', flexDirection: 'column', gap: '4px', fontSize: '0.82rem', fontWeight: 600 }}>
              <span>Yêu cầu chung / Ghi chú:</span>
              <input
                type="text"
                value={note}
                onChange={(e) => setNote(e.target.value)}
                placeholder="VD: Chụp ảnh lá và đất quanh gốc, đo độ ẩm nếu có"
                style={{ padding: '7px 10px', borderRadius: '6px', border: '1px solid #cbd5e1', fontSize: '0.88rem' }}
              />
            </label>
          </div>
          {errorMsg && (
            <div style={{ marginTop: '10px', padding: '8px 12px', background: '#fee2e2', color: '#991b1b', borderRadius: '6px', fontSize: '0.84rem' }}>
              {errorMsg}
            </div>
          )}
        </div>

        {/* Preview area */}
        <div style={{ padding: '20px 24px', overflowY: 'auto', flex: 1 }}>
          <div id="work-order-printable-area">
            <h2 style={{ textAlign: 'center', margin: '0 0 4px', fontSize: '1.15rem' }}>
              PHIẾU GIAO VIỆC XÁC MINH THỰC ĐỊA
            </h2>
            <p className="subtitle" style={{ textAlign: 'center', color: '#4b5563', fontSize: '0.85rem', margin: '0 0 14px' }}>
              Hệ thống giám sát nông nghiệp thông minh AgriScan (UAV &amp; GIS)
            </p>

            <div className="meta-grid" style={{
              display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '6px 20px',
              marginBottom: '14px', border: '1px solid #d1d5db', padding: '10px 12px', borderRadius: '6px', fontSize: '0.86rem',
            }}>
              <div><strong>Ngày lập phiếu:</strong> {new Date().toLocaleString('vi-VN')}</div>
              <div><strong>Tổng số điểm cần kiểm tra:</strong> {targetAlerts.length}</div>
              <div><strong>Người phụ trách:</strong> {assignee || '..........................................'}</div>
              <div><strong>Hạn hoàn thành:</strong> {dueDate || '..........................................'}</div>
              <div style={{ gridColumn: 'span 2' }}>
                <strong>Yêu cầu chung:</strong> {note || 'Kiểm tra trực tiếp hiện trạng cây trồng tại các tọa độ dưới đây, chụp ảnh minh chứng và nhập kết quả lên hệ thống.'}
              </div>
            </div>

            <table style={{ width: '100%', borderCollapse: 'collapse', fontSize: '0.82rem' }}>
              <thead>
                <tr style={{ background: '#f3f4f6' }}>
                  <th style={{ border: '1px solid #9ca3af', padding: '6px', width: '36px' }}>STT</th>
                  <th style={{ border: '1px solid #9ca3af', padding: '6px' }}>Mã cảnh báo</th>
                  <th style={{ border: '1px solid #9ca3af', padding: '6px' }}>Vùng / Đợt / Ô lưới</th>
                  <th style={{ border: '1px solid #9ca3af', padding: '6px' }}>Tọa độ GPS (Lat, Lon)</th>
                  <th style={{ border: '1px solid #9ca3af', padding: '6px' }}>Chỉ số &amp; Mức độ</th>
                  <th style={{ border: '1px solid #9ca3af', padding: '6px', minWidth: '140px' }}>Kết luận thực địa (Điền tay)</th>
                </tr>
              </thead>
              <tbody>
                {targetAlerts.length === 0 ? (
                  <tr>
                    <td colSpan={6} style={{ border: '1px solid #9ca3af', padding: '16px', textAlign: 'center', color: '#6b7280' }}>
                      Không có cảnh báo nào để xuất phiếu.
                    </td>
                  </tr>
                ) : (
                  targetAlerts.map((a, idx) => (
                    <tr key={a.id}>
                      <td style={{ border: '1px solid #9ca3af', padding: '6px', textAlign: 'center' }}>{idx + 1}</td>
                      <td style={{ border: '1px solid #9ca3af', padding: '6px', fontFamily: 'monospace' }}>
                        <strong>{a.alertCode}</strong>
                      </td>
                      <td style={{ border: '1px solid #9ca3af', padding: '6px' }}>
                        <div><strong>{a.plotName}</strong></div>
                        <div>{a.surveyCode}</div>
                        <div style={{ color: '#4b5563' }}>{a.unitCode}</div>
                      </td>
                      <td style={{ border: '1px solid #9ca3af', padding: '6px', fontFamily: 'monospace' }}>
                        {a.center?.[0] != null && a.center?.[1] != null
                          ? `${a.center[0].toFixed(5)}, ${a.center[1].toFixed(5)}`
                          : '—'}
                      </td>
                      <td style={{ border: '1px solid #9ca3af', padding: '6px' }}>
                        <div>{a.indexName}: <strong>{a.observedValue != null ? Number(a.observedValue).toFixed(3) : '—'}</strong></div>
                        <div>Mức: <strong>{(a.severity || '').toUpperCase()}</strong> ({a.priorityScore != null ? Number(a.priorityScore).toFixed(1) : '—'})</div>
                      </td>
                      <td style={{ border: '1px solid #9ca3af', padding: '6px', color: '#6b7280', fontSize: '0.76rem' }}>
                        ☐ Bình thường &nbsp; ☐ Thiếu nước<br />
                        ☐ Thiếu dinh dưỡng &nbsp; ☐ Sâu bệnh<br />
                        Ghi chú: ............................
                      </td>
                    </tr>
                  ))
                )}
              </tbody>
            </table>

            <div className="signatures" style={{
              display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '40px', marginTop: '28px', textAlign: 'center', fontSize: '0.86rem',
            }}>
              <div>
                <strong>Người giao việc</strong>
                <div className="sig-space" style={{ height: '56px' }} />
                <span>(Ký và ghi rõ họ tên)</span>
              </div>
              <div>
                <strong>Người thực hiện kiểm tra</strong>
                <div className="sig-space" style={{ height: '56px' }} />
                <span>{assignee || '(Ký và ghi rõ họ tên)'}</span>
              </div>
            </div>
          </div>
        </div>

        {/* Footer Actions */}
        <div style={{
          display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '10px',
          padding: '14px 24px', borderTop: '1px solid #e5e7eb', background: '#f8fafc',
        }}>
          <button
            type="button"
            onClick={onClose}
            style={{ padding: '8px 16px', borderRadius: '6px', border: '1px solid #cbd5e1', background: '#fff', cursor: 'pointer', fontWeight: 600 }}
          >
            Đóng
          </button>
          <div style={{ display: 'flex', gap: '10px', flexWrap: 'wrap' }}>
            <button
              type="button"
              disabled={exporting || targetAlerts.length === 0}
              onClick={() => handleExportFile('csv')}
              style={{ padding: '8px 14px', borderRadius: '6px', border: '1px solid #0284c7', background: '#fff', color: '#0284c7', cursor: 'pointer', fontWeight: 600 }}
            >
              📄 Tải CSV
            </button>
            <button
              type="button"
              disabled={exporting || targetAlerts.length === 0}
              onClick={() => handleExportFile('xlsx')}
              style={{ padding: '8px 14px', borderRadius: '6px', border: 'none', background: '#059669', color: '#fff', cursor: 'pointer', fontWeight: 600 }}
            >
              📊 {exporting ? 'Đang xuất...' : 'Tải Excel (.xlsx)'}
            </button>
            <button
              type="button"
              disabled={targetAlerts.length === 0}
              onClick={handlePrint}
              style={{ padding: '8px 14px', borderRadius: '6px', border: 'none', background: '#1e40af', color: '#fff', cursor: 'pointer', fontWeight: 600 }}
            >
              🖨️ In / Lưu PDF
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
