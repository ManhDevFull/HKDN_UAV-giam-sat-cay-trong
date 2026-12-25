import { useEffect, useMemo, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import { plotService } from '../../services/plotService';
import { surveyService } from '../../services/surveyService';
import { formatDateTimeLocale, toLocalDateTimeInput } from '../../utils/formatters';

const METHODS = ['drone', 'handheld', 'pole', 'fixed'];
const STATUS_OPTIONS = ['', 'PENDING', 'PROCESSING', 'COMPLETED', 'FAILED'];

const EMPTY_FILES = {
  orthomosaic: null,
  ndvi: null,
  vegetationMask: null,
  ndviPreview: null,
  orthoPreview: null,
  grid: null,
  statistics: null,
  alerts: null,
  processingReport: null,
};

function getStatusClass(status) {
  switch ((status || '').toUpperCase()) {
    case 'COMPLETED':
      return 'status-badge completed';
    case 'PROCESSING':
      return 'status-badge processing';
    case 'FAILED':
      return 'status-badge failed';
    default:
      return 'status-badge pending';
  }
}

export default function SurveysPage() {
  const [plots, setPlots] = useState([]);
  const [filterPlotId, setFilterPlotId] = useState('');
  const [filterStatus, setFilterStatus] = useState('');
  const [surveys, setSurveys] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

  const navigate = useNavigate();

  const [form, setForm] = useState({
    plotId: '',
    surveyCode: '',
    acquisitionMethod: 'drone',
    operator: '',
    cameraModel: '',
    cameraFilter: '',
    startedAt: new Date().toISOString().slice(0, 16),
    endedAt: '',
  });

  const [uploadTarget, setUploadTarget] = useState(null);
  const [uploadFiles, setUploadFiles] = useState(EMPTY_FILES);
  const [replaceExisting, setReplaceExisting] = useState(false);
  const [uploading, setUploading] = useState(false);
  const [uploadProgress, setUploadProgress] = useState(0);
  const [uploadReport, setUploadReport] = useState(null);
  const [uploadRowErrors, setUploadRowErrors] = useState([]);

  const [selectedResults, setSelectedResults] = useState(null);
  const [loadingResults, setLoadingResults] = useState(false);
  const [editingSurvey, setEditingSurvey] = useState(null);
  const [focusUnit, setFocusUnit] = useState(null);

  const handleUpdateSurvey = async (e) => {
    e.preventDefault();
    setError('');
    const targetId = editingSurvey.surveyId || editingSurvey.id;
    try {
      await surveyService.update(targetId, {
        operator: editingSurvey.operator || null,
        cameraFilter: editingSurvey.cameraFilter || null,
        startedAt: editingSurvey.startedAt ? new Date(editingSurvey.startedAt).toISOString() : null,
        endedAt: editingSurvey.endedAt ? new Date(editingSurvey.endedAt).toISOString() : null,
      });
      setNotice('Đã cập nhật thông tin đợt khảo sát.');
      setEditingSurvey(null);
      await loadSurveys(filterPlotId, filterStatus);
      if ((selectedResults?.surveyId || selectedResults?.id) === targetId) {
        const res = await surveyService.getResults(targetId);
        setSelectedResults(res);
      }
    } catch (err) {
      setError(err.message);
    }
  };

  const loadSurveys = async (plotId = filterPlotId, status = filterStatus) => {
    setLoading(true);
    setError('');
    try {
      const res = await surveyService.list({ plotId, status, size: 50 });
      setSurveys(res.items);
    } catch (err) {
      setError(err.message || 'Không thể tải danh sách đợt khảo sát từ Backend.');
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    plotService
      .list({ size: 50 })
      .then((res) => {
        setPlots(res.items);
        if (res.items.length > 0) {
          setForm((prev) => ({ ...prev, plotId: prev.plotId || res.items[0].id }));
        }
      })
      .catch((err) => {
        setError(err.message || 'Không thể tải danh sách vùng trồng.');
      });
  }, []);

  useEffect(() => {
    loadSurveys(filterPlotId, filterStatus);
  }, [filterPlotId, filterStatus]);

  useEffect(() => {
    if (!focusUnit) return;
    navigate(
      `/map?focusUnit=1&unitCode=${encodeURIComponent(focusUnit.unitCode)}&unitLat=${encodeURIComponent(
        String(focusUnit.centerLat)
      )}&unitLon=${encodeURIComponent(String(focusUnit.centerLon))}`
    );
  }, [focusUnit, navigate]);

  useEffect(() => {
    if (!selectedResults) return undefined;
    const handleKeyDown = (e) => {
      if (e.key === 'Escape' && !editingSurvey) {
        setSelectedResults(null);
      }
    };
    window.addEventListener('keydown', handleKeyDown);
    return () => window.removeEventListener('keydown', handleKeyDown);
  }, [selectedResults, editingSurvey]);

  useEffect(() => {
    if (!selectedResults) return undefined;
    const previousOverflow = document.body.style.overflow;
    document.body.style.overflow = 'hidden';
    return () => {
      document.body.style.overflow = previousOverflow;
    };
  }, [selectedResults]);

  // Sắp xếp ô lưới: ô CÓ số liệu NDVI (mean khác null) lên đầu,
  // ô đất trống / không có pixel (mean = null) xếp xuống cuối.
  // Giúp người dùng thấy các ô có dữ liệu ngay thay vì 20 ô rỗng ở đầu.
  const sortedIndexValues = useMemo(() => {
    const raw = selectedResults?.indexValues || [];
    const hasData = (iv) =>
      iv.meanValue != null ||
      iv.medianValue != null ||
      iv.minValue != null ||
      iv.maxValue != null;
    const withData = [];
    const empty = [];
    raw.forEach((iv) => (hasData(iv) ? withData : empty).push(iv));
    return [...withData, ...empty];
  }, [selectedResults]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError('');
    setNotice('');
    try {
      if (form.endedAt && new Date(form.endedAt) < new Date(form.startedAt)) {
        setError('Thời gian kết thúc không được nhỏ hơn thời gian bắt đầu.');
        return;
      }
      await surveyService.create({
        plotId: form.plotId,
        surveyCode: form.surveyCode,
        startedAt: new Date(form.startedAt).toISOString(),
        endedAt: form.endedAt ? new Date(form.endedAt).toISOString() : null,
        acquisitionMethod: form.acquisitionMethod,
        operator: form.operator || null,
        cameraModel: form.cameraModel || null,
        cameraFilter: form.cameraFilter || null,
      });
      setForm((prev) => ({ ...prev, surveyCode: '', endedAt: '' }));
      setNotice('Đã tạo đợt khảo sát mới thành công.');
      await loadSurveys(filterPlotId, filterStatus);
    } catch (err) {
      setError(err.message);
    }
  };

  const openUploadPanel = (survey) => {
    setError('');
    setNotice('');
    setUploadReport(null);
    setUploadRowErrors([]);
    setUploadProgress(0);
    setUploadFiles(EMPTY_FILES);
    setUploadTarget(survey);
    setReplaceExisting(survey.processingStatus === 'COMPLETED');
  };

  const handleFileChange = (key, fileList) => {
    const file = fileList && fileList[0] ? fileList[0] : null;
    setUploadFiles((prev) => ({ ...prev, [key]: file }));
  };

  const handleDrop = (e) => {
    e.preventDefault();
    const files = Array.from(e.dataTransfer.files);
    const newFiles = { ...uploadFiles };
    files.forEach((file) => {
      const name = file.name.toLowerCase();
      if (name.includes('orthomosaic')) newFiles.orthomosaic = file;
      else if (name.includes('ortho_preview')) newFiles.orthoPreview = file;
      else if (name.includes('ndvi_preview')) newFiles.ndviPreview = file;
      else if (name.includes('ndvi')) newFiles.ndvi = file;
      else if (name.includes('vegetation')) newFiles.vegetationMask = file;
      else if (name.includes('grid')) newFiles.grid = file;
      else if (name.includes('stat')) newFiles.statistics = file;
      else if (name.includes('alert')) newFiles.alerts = file;
      else if (name.includes('summary') || name.includes('report')) newFiles.processingReport = file;
    });
    setUploadFiles(newFiles);
  };

  const handleUploadSubmit = async (e) => {
    e.preventDefault();
    if (!uploadTarget) return;
    const hasAny = Object.values(uploadFiles).some(Boolean);
    if (!hasAny) {
      setError('Vui lòng chọn ít nhất một tệp kết quả từ Nhóm B để tải lên.');
      return;
    }

    setError('');
    setNotice('');
    setUploadRowErrors([]);
    setUploading(true);
    setUploadProgress(0);
    try {
      const report = await surveyService.uploadProcessingResults(uploadTarget.id, uploadFiles, {
        replace: replaceExisting,
        onProgress: setUploadProgress,
      });
      setUploadReport(report);
      setNotice(`Đã import kết quả cho đợt khảo sát ${report.surveyCode}.`);
      await loadSurveys(filterPlotId, filterStatus);
      const refreshedResults = await surveyService.getResults(uploadTarget.id);
      if (refreshedResults) {
        setSelectedResults(refreshedResults);
      }
    } catch (err) {
      setError(err.message);
      if (Array.isArray(err.rowErrors)) {
        setUploadRowErrors(err.rowErrors);
      }
    } finally {
      setUploading(false);
    }
  };

  const handleViewResults = async (survey) => {
    setError('');
    setLoadingResults(true);
    try {
      const res = await surveyService.getResults(survey.id);
      if (!res) {
        setError('Chưa tải được kết quả từ Backend (kiểm tra kết nối máy chủ).');
        setSelectedResults(null);
        return;
      }
      setSelectedResults(res);
    } catch (err) {
      setError(err.message || 'Không thể tải chi tiết kết quả đợt khảo sát.');
      setSelectedResults(null);
    } finally {
      setLoadingResults(false);
    }
  };

  const handleDeleteSurvey = async (survey) => {
    setError('');
    setNotice('');
    try {
      await surveyService.remove(survey.id);
      setNotice(`Đã xóa đợt khảo sát ${survey.surveyCode}.`);
      if (uploadTarget?.id === survey.id) setUploadTarget(null);
      if (selectedResults?.surveyId === survey.id) setSelectedResults(null);
      await loadSurveys(filterPlotId, filterStatus);
    } catch (err) {
      setError(err.message);
    }
  };

  return (
    <div>
      <div className="page-header" style={{ flexWrap: 'wrap' }}>
        <h2>Quản lý Đợt khảo sát (Surveys) &amp; Upload kết quả</h2>
        <div className="map-toolbar">
          <select
            value={filterPlotId}
            onChange={(e) => setFilterPlotId(e.target.value)}
            style={{ padding: '8px 10px', borderRadius: 6, border: '1px solid #d1d5db' }}
          >
            <option value="">Tất cả vùng trồng (Plots)</option>
            {plots.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>

          <select
            value={filterStatus}
            onChange={(e) => setFilterStatus(e.target.value)}
            style={{ padding: '8px 10px', borderRadius: 6, border: '1px solid #d1d5db' }}
          >
            {STATUS_OPTIONS.map((st) => (
              <option key={st || 'all'} value={st}>
                {st ? `Trạng thái: ${st}` : 'Tất cả trạng thái'}
              </option>
            ))}
          </select>
        </div>
      </div>

      {error && (
        <div className="demo-banner" style={{ background: '#fee2e2', borderColor: '#ef4444', color: '#991b1b' }}>
          {error}
        </div>
      )}

      {notice && (
        <div className="demo-banner" style={{ background: '#dcfce7', borderColor: '#16a34a', color: '#166534' }}>
          {notice}
        </div>
      )}

      <div className="card" style={{ marginBottom: 20 }}>
        <h3>Tạo đợt khảo sát mới</h3>
        <form onSubmit={handleSubmit}>
          <div className="form-grid" style={{ marginBottom: 12 }}>
            <label className="form-field">
              <span>Vùng trồng (Plot) *</span>
              <select
                required
                value={form.plotId}
                onChange={(e) => setForm({ ...form, plotId: e.target.value })}
              >
                {plots.map((p) => (
                  <option key={p.id} value={p.id}>
                    {p.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="form-field">
              <span>Mã khảo sát (survey_code) *</span>
              <input
                required
                value={form.surveyCode}
                onChange={(e) => setForm({ ...form, surveyCode: e.target.value })}
                placeholder="VD: SRV-20261207-01"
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
              <span>Thời gian kết thúc</span>
              <input
                type="datetime-local"
                value={form.endedAt}
                onChange={(e) => setForm({ ...form, endedAt: e.target.value })}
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
                placeholder="VD: MAPIR Survey3W"
              />
            </label>
            <label className="form-field">
              <span>Bộ lọc (Filter)</span>
              <input
                value={form.cameraFilter}
                onChange={(e) => setForm({ ...form, cameraFilter: e.target.value })}
                placeholder="VD: RGN (Red-Green-NIR)"
              />
            </label>
          </div>
          <button type="submit" className="btn btn-primary" disabled={!form.plotId}>
            Tạo Survey
          </button>
        </form>
      </div>

      {uploadTarget && (
        <div className="card" style={{ marginBottom: 20, borderColor: '#16a34a' }}>
          <div className="page-header" style={{ marginBottom: 10 }}>
            <h3 style={{ margin: 0 }}>
              Upload kết quả xử lý Nhóm B — <code>{uploadTarget.surveyCode}</code> ({uploadTarget.plotName})
            </h3>
            <button type="button" className="btn" onClick={() => setUploadTarget(null)} disabled={uploading}>
              Đóng
            </button>
          </div>

          <p style={{ margin: '0 0 12px', color: '#4b5563', fontSize: '0.88rem' }}>
            Gửi gói kết quả qua <code>POST /api/surveys/{uploadTarget.id}/processing-results</code>. Tệp GeoJSON cần
            chuẩn WGS84 (<code>EPSG:4326</code>).
          </p>

          <form onSubmit={handleUploadSubmit}>
            <div
              style={{
                border: '2px dashed #16a34a',
                borderRadius: 12,
                padding: 20,
                textAlign: 'center',
                backgroundColor: '#f0fdf4',
                marginBottom: 16,
                cursor: 'pointer',
              }}
              onDragOver={(e) => e.preventDefault()}
              onDrop={handleDrop}
              onClick={() => document.getElementById('file-input-all')?.click()}
            >
              <div style={{ fontSize: '1.2rem', fontWeight: 600, color: '#15803d', marginBottom: 4 }}>
                ☁️ Kéo và thả tất cả các tệp kết quả vào đây
              </div>
              <div style={{ fontSize: '0.85rem', color: '#4b5563' }}>
                Hệ thống sẽ tự động phân loại Orthomosaic, NDVI, Grid, Alerts, Statistics... dựa trên tên tệp
              </div>
              <input
                id="file-input-all"
                type="file"
                multiple
                style={{ display: 'none' }}
                onChange={(e) => handleDrop({ preventDefault: () => {}, dataTransfer: { files: e.target.files } })}
              />
            </div>

            <div style={{ display: 'flex', flexDirection: 'column', gap: 24, marginBottom: 20 }}>
              {[
                {
                  title: 'Bản đồ & ảnh UAV',
                  icon: '🗺️',
                  desc: 'Dữ liệu bản đồ raster và ảnh xem trước NDVI',
                  columns: 'repeat(4, minmax(0, 1fr))',
                  items: [
                    { key: 'orthomosaic', label: 'Orthomosaic', ext: '.tif', fileIcon: '🗺️' },
                    { key: 'ndvi', label: 'NDVI', ext: '.tif', fileIcon: '🌿' },
                    { key: 'vegetationMask', label: 'Vegetation Mask', ext: '.tif', fileIcon: '🌲' },
                    { key: 'ndviPreview', label: 'NDVI Preview', ext: '.png', fileIcon: '🖼️' },
                    { key: 'orthoPreview', label: 'Ortho Preview', ext: '.png/.jpg/.webp', fileIcon: '🖼️' },
                  ],
                },
                {
                  title: 'Dữ liệu phân tích',
                  icon: '📊',
                  desc: 'Kết quả phân tích lưới, thống kê và cảnh báo sức khỏe cây trồng',
                  columns: 'repeat(3, minmax(0, 1fr))',
                  items: [
                    { key: 'grid', label: 'Grid GeoJSON', ext: '.geojson', fileIcon: '📐' },
                    { key: 'statistics', label: 'Statistics', ext: '.json/csv', fileIcon: '📈' },
                    { key: 'alerts', label: 'Alerts GeoJSON', ext: '.geojson', fileIcon: '🚨' },
                  ],
                },
                {
                  title: 'Báo cáo xử lý',
                  icon: '📄',
                  desc: 'Tóm tắt kết quả xử lý từ hệ thống',
                  columns: '1fr',
                  isBanner: true,
                  items: [
                    { key: 'processingReport', label: 'Processing Report', ext: '.json', fileIcon: '📋' },
                  ],
                },
              ].map((section) => {
                const selectedCount = section.items.filter((item) => uploadFiles[item.key]).length;
                return (
                  <div key={section.title} style={{ border: '1px solid #e2e8f0', borderRadius: 12, padding: 18, backgroundColor: '#ffffff', boxShadow: '0 1px 3px 0 rgba(0, 0, 0, 0.05)' }}>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 12, marginBottom: 16 }}>
                      <div style={{ width: 40, height: 40, borderRadius: 10, backgroundColor: '#f1f5f9', display: 'flex', alignItems: 'center', justifyContent: 'center', fontSize: '1.25rem' }}>
                        {section.icon}
                      </div>
                      <div style={{ flex: 1 }}>
                        <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
                          <h4 style={{ margin: 0, fontSize: '1rem', fontWeight: 600, color: '#0f172a' }}>{section.title}</h4>
                          <span style={{
                            backgroundColor: selectedCount > 0 ? '#dcfce7' : '#f1f5f9',
                            color: selectedCount > 0 ? '#166534' : '#64748b',
                            padding: '1px 8px',
                            borderRadius: 12,
                            fontSize: '0.7rem',
                            fontWeight: 600
                          }}>
                            {selectedCount}/{section.items.length} file
                          </span>
                        </div>
                        <p style={{ margin: 0, fontSize: '0.8rem', color: '#64748b' }}>{section.desc}</p>
                      </div>
                    </div>

                    <div style={{ display: 'grid', gridTemplateColumns: section.columns, gap: 12 }}>
                      {section.items.map((item) => {
                        const file = uploadFiles[item.key];
                        return (
                          <div
                            key={item.key}
                            onClick={() => document.getElementById(`file-input-${item.key}`)?.click()}
                            style={{
                              position: 'relative',
                              padding: section.isBanner ? '16px 20px' : '14px',
                              borderRadius: 12,
                              border: file ? '1.5px solid #10b981' : '1px dashed #cbd5e1',
                              backgroundColor: file ? '#ecfdf5' : '#f8fafc',
                              cursor: 'pointer',
                              transition: 'all 0.2s ease',
                              display: section.isBanner ? 'flex' : 'flex',
                              flexDirection: section.isBanner ? 'row' : 'column',
                              alignItems: section.isBanner ? 'center' : 'stretch',
                              gap: section.isBanner ? 16 : 10,
                            }}
                            onMouseEnter={(e) => {
                              if (!file) {
                                e.currentTarget.style.borderColor = '#2563eb';
                                e.currentTarget.style.backgroundColor = '#eff6ff';
                              }
                            }}
                            onMouseLeave={(e) => {
                              if (!file) {
                                e.currentTarget.style.borderColor = '#cbd5e1';
                                e.currentTarget.style.backgroundColor = '#f8fafc';
                              }
                            }}
                          >
                            <input
                              id={`file-input-${item.key}`}
                              type="file"
                              style={{ display: 'none' }}
                              onChange={(e) => handleFileChange(item.key, e.target.files)}
                            />

                            <div style={{ display: 'flex', alignItems: 'center', justifyContent: 'space-between', width: '100%' }}>
                              <div style={{ display: 'flex', alignItems: 'center', gap: 10 }}>
                                {file && (
                                  <div style={{
                                    width: 32,
                                    height: 32,
                                    borderRadius: 8,
                                    backgroundColor: '#d1fae5',
                                    display: 'flex',
                                    alignItems: 'center',
                                    justifyContent: 'center',
                                    fontSize: '0.9rem',
                                    flexShrink: 0,
                                  }}>
                                    ✅
                                  </div>
                                )}
                                <div>
                                  <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                                    <span style={{ fontSize: '0.88rem', fontWeight: 600, color: '#0f172a' }}>
                                      {item.label}
                                    </span>
                                    <span style={{
                                      fontSize: '0.65rem',
                                      fontWeight: 600,
                                      padding: '1px 6px',
                                      borderRadius: 4,
                                      backgroundColor: file ? '#a7f3d0' : '#e2e8f0',
                                      color: file ? '#065f46' : '#475569',
                                    }}>
                                      {item.ext}
                                    </span>
                                  </div>
                                  {!section.isBanner && (
                                    <div style={{ fontSize: '0.72rem', color: '#64748b', marginTop: 2 }}>
                                      {file ? (
                                        <span style={{ color: '#059669', fontWeight: 500 }}>
                                          {file.name} ({Math.round(file.size / 1024)} KB)
                                        </span>
                                      ) : (
                                        'Kéo thả hoặc bấm để chọn'
                                      )}
                                    </div>
                                  )}
                                </div>
                              </div>

                              {file && (
                                <button
                                  type="button"
                                  onClick={(e) => {
                                    e.stopPropagation();
                                    handleFileChange(item.key, null);
                                  }}
                                  style={{
                                    background: 'none',
                                    border: 'none',
                                    cursor: 'pointer',
                                    fontSize: '0.9rem',
                                    color: '#ef4444',
                                    padding: 4,
                                  }}
                                  title="Xóa tệp"
                                >
                                  ✕
                                </button>
                              )}
                            </div>

                            {section.isBanner && (
                              <div style={{ fontSize: '0.78rem', color: file ? '#059669' : '#64748b', marginLeft: 'auto', textAlign: 'right' }}>
                                {file ? (
                                  <span style={{ fontWeight: 500 }}>
                                    {file.name} ({Math.round(file.size / 1024)} KB)
                                  </span>
                                ) : (
                                  'Kéo thả hoặc bấm để chọn tệp báo cáo'
                                )}
                              </div>
                            )}
                          </div>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </div>

            <label className="layer-toggle" style={{ marginBottom: 12 }}>
              <input
                type="checkbox"
                checked={replaceExisting}
                onChange={(e) => setReplaceExisting(e.target.checked)}
              />
              <span>Ghi đè dữ liệu thống kê / cảnh báo đã import trước đó (<code>replace=true</code>)</span>
            </label>

            {uploading && (
              <div style={{ marginBottom: 12 }}>
                <div style={{ fontSize: '0.85rem', marginBottom: 4 }}>Đang tải lên: {uploadProgress}%</div>
                <div className="progress-track">
                  <div className="progress-fill" style={{ width: `${uploadProgress}%` }} />
                </div>
              </div>
            )}

            <button type="submit" className="btn btn-primary" disabled={uploading}>
              {uploading ? 'Đang upload & import...' : 'Tải lên & Import kết quả'}
            </button>
          </form>

          {uploadRowErrors.length > 0 && (
            <div style={{ marginTop: 12 }}>
              <h4 style={{ margin: '0 0 8px', color: '#991b1b' }}>
                Chi tiết dòng lỗi khi import (đã rollback toàn bộ giao dịch)
              </h4>
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Dòng</th>
                    <th>Trường</th>
                    <th>Mô tả lỗi</th>
                  </tr>
                </thead>
                <tbody>
                  {uploadRowErrors.map((re, idx) => (
                    <tr key={idx}>
                      <td>{re.rowNumber}</td>
                      <td><code>{re.field}</code></td>
                      <td>{re.message}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}

          {uploadReport && (
            <div className="import-report">
              <strong>Import Report ({uploadReport.surveyCode}):</strong>{' '}
              <span>{uploadReport.filesSaved} file đã lưu</span> ·{' '}
              <span>{uploadReport.analysisUnitsCreated} unit mới</span> ·{' '}
              <span>{uploadReport.analysisUnitsReused} unit dùng lại</span> ·{' '}
              <span>{uploadReport.indexValuesSaved} chỉ số</span> ·{' '}
              <span>{uploadReport.alertsSaved} cảnh báo</span>
              {uploadReport.warnings?.length > 0 && (
                <ul style={{ margin: '8px 0 0', paddingLeft: 18 }}>
                  {uploadReport.warnings.map((w, idx) => (
                    <li key={idx}>{w}</li>
                  ))}
                </ul>
              )}
            </div>
          )}
        </div>
      )}

      {loading ? (
        <div className="card">Đang tải danh sách đợt khảo sát...</div>
      ) : surveys.length === 0 ? (
        <div className="card">Chưa có đợt khảo sát nào phù hợp bộ lọc.</div>
      ) : (
        <table className="data-table">
          <thead>
            <tr>
              <th>Mã khảo sát</th>
              <th>Vùng trồng</th>
              <th>Thời gian</th>
              <th>Phương thức</th>
              <th>Thiết bị</th>
              <th>Trạng thái</th>
              <th>Thao tác</th>
            </tr>
          </thead>
          <tbody>
            {surveys.map((s) => (
              <tr key={s.id}>
                <td>
                  <strong>{s.surveyCode}</strong>
                </td>
                <td>{s.plotName || '—'}</td>
                <td>{formatDateTimeLocale(s.startedAt)}</td>
                <td>{s.acquisitionMethod}</td>
                <td>{s.cameraModel || '—'}</td>
                <td>
                  <span className={getStatusClass(s.processingStatus)}>{s.processingStatus}</span>
                </td>
                <td>
                  <div className="action-group">
                    <button
                      type="button"
                      className="btn btn-primary btn-sm"
                      onClick={() => openUploadPanel(s)}
                    >
                      {s.processingStatus === 'COMPLETED' ? 'Upload lại' : 'Upload kết quả'}
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm"
                      disabled={loadingResults}
                      onClick={() => handleViewResults(s)}
                    >
                      Chi tiết
                    </button>
                    <Link
                      to={`/map?plotId=${encodeURIComponent(s.plotId)}&surveyId=${encodeURIComponent(s.id)}`}
                      className="btn btn-sm"
                      style={{ textDecoration: 'none', color: 'inherit' }}
                    >
                      Bản đồ
                    </Link>
                    <button
                      type="button"
                      className="btn btn-danger btn-sm"
                      disabled={s.processingStatus === 'COMPLETED'}
                      title={
                        s.processingStatus === 'COMPLETED'
                          ? 'Không thể xóa đợt khảo sát đã có kết quả import'
                          : 'Xóa đợt khảo sát'
                      }
                      onClick={() => handleDeleteSurvey(s)}
                    >
                      Xóa
                    </button>
                  </div>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}

      {selectedResults && (
        <div
          className="modal-overlay"
          style={{ position: 'fixed', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: 'rgba(0,0,0,0.5)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000 }}
          onClick={() => setSelectedResults(null)}
        >
          <div
            className="card"
            style={{
              width: '90vw',
              maxWidth: '1152px',
              maxHeight: '90vh',
              margin: 0,
              display: 'flex',
              flexDirection: 'column',
              overflow: 'hidden',
            }}
            onClick={(e) => e.stopPropagation()}
          >
            {/* Vùng cố định phía trên: tiêu đề, thông tin tổng quan, nút tải, tiêu đề mục, hàng tiêu đề bảng */}
            <div style={{ flex: 'none' }}>
              <div
                className="page-header"
                style={{
                  position: 'sticky',
                  top: '-16px',
                  zIndex: 10,
                  margin: '-16px -16px 10px',
                  padding: '16px 16px 10px',
                  backgroundColor: '#ffffff',
                  borderBottom: '1px solid #e5e7eb',
                  borderRadius: '10px 10px 0 0',
                }}
              >
                <h3 style={{ margin: 0 }}>
                  Chi tiết kết quả Survey: <code>{selectedResults.surveyCode}</code>
                </h3>
                <div style={{ display: 'flex', gap: '8px' }}>
                  <button type="button" className="btn btn-primary btn-sm" onClick={() => setEditingSurvey(selectedResults)}>
                    Chỉnh sửa thông tin
                  </button>
                  <button type="button" className="btn btn-sm" onClick={() => setSelectedResults(null)}>
                    Đóng
                  </button>
                </div>
              </div>

              <div className="survey-status-bar" style={{ display: 'grid', gridTemplateColumns: 'repeat(auto-fit, minmax(200px, 1fr))', gap: '10px', marginBottom: '16px' }}>
                <span>
                  <strong>Plot:</strong> {selectedResults.plotName}
                </span>
                <span>
                  <strong>Trạng thái:</strong> {selectedResults.processingStatus}
                </span>
                <span>
                  <strong>Bắt đầu:</strong> {formatDateTimeLocale(selectedResults.startedAt || selectedResults.surveyDate)}
                </span>
                <span>
                  <strong>Kết thúc:</strong> {formatDateTimeLocale(selectedResults.endedAt)}
                </span>
                <span>
                  <strong>Người vận hành:</strong> {selectedResults.operator || '—'}
                </span>
                <span>
                  <strong>Bộ lọc:</strong> {selectedResults.cameraFilter || '—'}
                </span>
                <span>
                  <strong>Số ô phân tích:</strong> {selectedResults.analysisUnitCount}
                </span>
                <span>
                  <strong>Số cảnh báo:</strong> {selectedResults.alertCount}
                </span>
              </div>

              <div className="file-links-row">
                {[
                  ['Orthomosaic', selectedResults.orthomosaicDownloadUrl],
                  ['Ortho Preview', selectedResults.orthoPreviewUrl],
                  ['NDVI Raster', selectedResults.ndviDownloadUrl],
                  ['NDVI Preview', selectedResults.ndviPreviewUrl],
                  ['Vegetation Mask', selectedResults.vegetationMaskDownloadUrl],
                  ['Grid GeoJSON', selectedResults.gridDownloadUrl],
                  ['Statistics', selectedResults.statisticsDownloadUrl],
                  ['Alerts GeoJSON', selectedResults.alertsDownloadUrl],
                  ['Processing Report', selectedResults.processingReportDownloadUrl],
                ]
                  .filter(([, url]) => Boolean(url))
                  .map(([label, url]) => (
                    <a
                      key={label}
                      href={surveyService.resolveFileUrl(url)}
                      target="_blank"
                      rel="noreferrer"
                      className="btn btn-sm"
                      style={{ textDecoration: 'none', color: '#15803d' }}
                    >
                      Tải {label}
                    </a>
                  ))}
              </div>

              {selectedResults.indexValues?.length > 0 && (
                <div style={{ marginTop: 14 }}>
                  <h4 style={{ margin: '0 0 8px' }}>
                    Thống kê chỉ số theo ô lưới ({selectedResults.indexValues.length} bản ghi)
                  </h4>
                  {(() => {
                    const emptyCount = sortedIndexValues.filter(
                      (iv) =>
                        iv.meanValue == null &&
                        iv.medianValue == null &&
                        iv.minValue == null &&
                        iv.maxValue == null
                    ).length;
                    if (emptyCount > 0 && emptyCount < sortedIndexValues.length) {
                      return (
                        <p
                          style={{
                            margin: '0 0 8px',
                            fontSize: '0.82rem',
                            color: '#6b7280',
                          }}
                        >
                          {sortedIndexValues.length - emptyCount}/{sortedIndexValues.length} ô có
                          số liệu NDVI; {emptyCount} ô đất trống / không có pixel được xếp xuống
                          cuối.
                        </p>
                      );
                    }
                    return null;
                  })()}
                  <table className="data-table" style={{ width: '100%', marginBottom: 0, tableLayout: 'fixed', borderBottom: 'none', borderRadius: '10px 10px 0 0' }}>
                    <thead>
                      <tr>
                        <th style={{ width: '16%' }}>Unit Code</th>
                        <th style={{ width: '8%' }}>Chỉ số</th>
                        <th style={{ width: '10%' }}>Mean</th>
                        <th style={{ width: '10%' }}>Median</th>
                        <th style={{ width: '9%' }}>Std</th>
                        <th style={{ width: '14%' }}>Min / Max</th>
                        <th style={{ width: '7%' }}>Pixel</th>
                        <th style={{ width: '17%' }}>Vị trí (Vĩ / Kinh độ)</th>
                        <th style={{ width: '13%' }}>Hành động</th>
                      </tr>
                    </thead>
                  </table>
                </div>
              )}
            </div>

            {/* Vùng được phép cuộn dọc: dữ liệu bảng (tbody) và Processing Report */}
            <div style={{ flex: 1, overflowY: 'auto' }}>
              {selectedResults.indexValues?.length > 0 && (
                <table className="data-table" style={{ width: '100%', tableLayout: 'fixed', borderRadius: '0 0 10px 10px' }}>
                  <tbody>
                    {sortedIndexValues.slice(0, 20).map((iv) => {
                      const lat = iv.centerLat != null ? iv.centerLat.toFixed(5) : '—';
                      const lon = iv.centerLon != null ? iv.centerLon.toFixed(5) : '—';
                      const hasPos = iv.centerLat != null && iv.centerLon != null;
                      const isEmptyUnit =
                        iv.meanValue == null &&
                        iv.medianValue == null &&
                        iv.minValue == null &&
                        iv.maxValue == null;
                      return (
                        <tr key={iv.id}>
                          <td style={{ width: '16%' }}>
                            {(() => {
                              const sep = (iv.unitCode || '').indexOf(':');
                              if (sep === -1) {
                                return (
                                  <code style={{ overflowWrap: 'anywhere' }}>{iv.unitCode || '—'}</code>
                                );
                              }
                              return (
                                <code>
                                  {iv.unitCode.slice(0, sep)}
                                  <span
                                    style={{
                                      display: 'block',
                                      fontSize: '0.75rem',
                                      color: '#6b7280',
                                      overflowWrap: 'anywhere',
                                    }}
                                  >
                                    {iv.unitCode.slice(sep + 1)}
                                  </span>
                                </code>
                              );
                            })()}
                          </td>
                          <td style={{ width: '8%', whiteSpace: 'nowrap' }}>
                            {iv.indexName}
                            {isEmptyUnit && (
                              <span style={{ color: '#9ca3af', fontSize: '0.75rem' }}>
                                {' '}· Đất trống
                              </span>
                            )}
                          </td>
                          <td style={{ width: '10%' }}>{iv.meanValue != null ? iv.meanValue.toFixed(4) : '—'}</td>
                          <td style={{ width: '10%' }}>{iv.medianValue != null ? iv.medianValue.toFixed(4) : '—'}</td>
                          <td style={{ width: '9%' }}>{iv.stdValue != null ? iv.stdValue.toFixed(4) : '—'}</td>
                          <td style={{ width: '14%' }}>
                            {iv.minValue != null ? iv.minValue.toFixed(3) : '—'} /{' '}
                            {iv.maxValue != null ? iv.maxValue.toFixed(3) : '—'}
                          </td>
                          <td style={{ width: '7%' }}>{iv.pixelCount ?? '—'}</td>
                          <td style={{ width: '17%' }}>
                            {hasPos ? (
                              <span style={{ whiteSpace: 'nowrap' }}>
                                {lat} / {lon}
                              </span>
                            ) : (
                              <span style={{ color: '#9ca3af' }}>Chưa xác định</span>
                            )}
                          </td>
                          <td style={{ width: '13%' }}>
                            <button
                              type="button"
                              className="btn btn-sm"
                              disabled={!hasPos}
                              style={{ fontSize: '0.75rem', padding: '4px 8px' }}
                              onClick={() =>
                                hasPos &&
                                setFocusUnit({
                                  unitCode: iv.unitCode,
                                  centerLat: iv.centerLat,
                                  centerLon: iv.centerLon,
                                })
                              }
                            >
                              Xem trên bản đồ
                            </button>
                          </td>
                        </tr>
                      );
                    })}
                  </tbody>
                </table>
              )}

              {selectedResults.processingReport && (
                <div style={{ marginTop: 14 }}>
                  <h4 style={{ margin: '0 0 8px' }}>Processing Report (summary.json)</h4>
                  <pre className="json-preview">
                    {JSON.stringify(selectedResults.processingReport, null, 2)}
                  </pre>
                </div>
              )}
            </div>
          </div>
        </div>
      )}
      {editingSurvey && (
        <div className="modal-overlay" style={{ position: 'fixed', top: 0, left: 0, right: 0, bottom: 0, backgroundColor: 'rgba(0,0,0,0.5)', display: 'flex', alignItems: 'center', justifyContent: 'center', zIndex: 1000 }}>
          <div className="card" style={{ width: '600px', maxHeight: '90vh', overflowY: 'auto' }}>
            <h3 style={{ marginBottom: '16px' }}>Chỉnh sửa thông tin Survey: {editingSurvey.surveyCode}</h3>
            <form onSubmit={handleUpdateSurvey}>
              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px', marginBottom: '12px' }}>
                <label className="form-field">
                  <span>Thời gian bắt đầu</span>
                  <input
                    type="datetime-local"
                    value={toLocalDateTimeInput(editingSurvey.startedAt)}
                    onChange={(e) => setEditingSurvey({ ...editingSurvey, startedAt: e.target.value })}
                  />
                </label>
                <label className="form-field">
                  <span>Thời gian kết thúc</span>
                  <input
                    type="datetime-local"
                    value={toLocalDateTimeInput(editingSurvey.endedAt)}
                    onChange={(e) => setEditingSurvey({ ...editingSurvey, endedAt: e.target.value })}
                  />
                </label>
              </div>

              <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: '12px', marginBottom: '12px' }}>
                <label className="form-field">
                  <span>Người vận hành</span>
                  <input
                    value={editingSurvey.operator || ''}
                    onChange={(e) => setEditingSurvey({ ...editingSurvey, operator: e.target.value })}
                    placeholder="VD: Nguyễn Văn An"
                  />
                </label>
                <label className="form-field">
                  <span>Bộ lọc (Filter)</span>
                  <input
                    value={editingSurvey.cameraFilter || ''}
                    onChange={(e) => setEditingSurvey({ ...editingSurvey, cameraFilter: e.target.value })}
                    placeholder="VD: RGN (Red-Green-NIR)"
                  />
                </label>
              </div>

              <div style={{ display: 'flex', gap: 10, marginTop: 20, justifyContent: 'flex-end' }}>
                <button type="button" className="btn" onClick={() => setEditingSurvey(null)}>Hủy</button>
                <button type="submit" className="btn btn-primary">Lưu thay đổi</button>
              </div>
            </form>
          </div>
        </div>
      )}
    </div>
  );
}
