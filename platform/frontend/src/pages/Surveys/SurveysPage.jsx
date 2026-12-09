import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { plotService } from '../../services/plotService';
import { surveyService } from '../../services/surveyService';

const METHODS = ['drone', 'handheld', 'pole', 'fixed'];
const STATUS_OPTIONS = ['', 'PENDING', 'PROCESSING', 'COMPLETED', 'FAILED'];

const EMPTY_FILES = {
  orthomosaic: null,
  ndvi: null,
  vegetationMask: null,
  ndviPreview: null,
  grid: null,
  statistics: null,
  alerts: null,
  processingReport: null,
};

function formatDateTime(iso) {
  if (!iso) return '—';
  const date = new Date(iso);
  return Number.isNaN(date.getTime()) ? iso : date.toLocaleString('vi-VN');
}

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
  const [isDemo, setIsDemo] = useState(false);
  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');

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

  const loadSurveys = async (plotId = filterPlotId, status = filterStatus) => {
    setLoading(true);
    try {
      const res = await surveyService.list({ plotId, status, size: 50 });
      setSurveys(res.items);
      setIsDemo(res.isDemo);
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    plotService.list({ size: 50 }).then((res) => {
      setPlots(res.items);
      if (res.items.length > 0) {
        setForm((prev) => ({ ...prev, plotId: prev.plotId || res.items[0].id }));
      }
    });
  }, []);

  useEffect(() => {
    loadSurveys(filterPlotId, filterStatus);
  }, [filterPlotId, filterStatus]);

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

      {isDemo && (
        <div className="demo-banner">
          <strong>Chế độ DEMO:</strong> Đang hiển thị lịch sử khảo sát mẫu từ <code>surveys.mock.json</code>. Cần bật
          Backend Spring Boot để tạo survey và upload kết quả thật.
        </div>
      )}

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
          <button type="submit" className="btn btn-primary" disabled={!form.plotId || isDemo}>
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
            <div className="form-grid" style={{ marginBottom: 12 }}>
              <label className="form-field">
                <span>orthomosaic (maps/orthomosaic.tif hoặc ảnh)</span>
                <input
                  type="file"
                  accept=".tif,.tiff,.png,.jpg,.jpeg"
                  onChange={(e) => handleFileChange('orthomosaic', e.target.files)}
                />
              </label>
              <label className="form-field">
                <span>ndvi (maps/ndvi.tif hoặc ảnh)</span>
                <input
                  type="file"
                  accept=".tif,.tiff,.png,.jpg,.jpeg"
                  onChange={(e) => handleFileChange('ndvi', e.target.files)}
                />
              </label>
              <label className="form-field">
                <span>vegetationMask (maps/vegetation_mask.tif)</span>
                <input
                  type="file"
                  accept=".tif,.tiff"
                  onChange={(e) => handleFileChange('vegetationMask', e.target.files)}
                />
              </label>
              <label className="form-field">
                <span>ndviPreview (maps/ndvi_preview.png)</span>
                <input
                  type="file"
                  accept=".png,.jpg,.jpeg,.webp"
                  onChange={(e) => handleFileChange('ndviPreview', e.target.files)}
                />
              </label>
              <label className="form-field">
                <span>grid (maps/grid.geojson)</span>
                <input
                  type="file"
                  accept=".geojson,.json"
                  onChange={(e) => handleFileChange('grid', e.target.files)}
                />
              </label>
              <label className="form-field">
                <span>statistics (maps/statistics.json, .csv hoặc .xlsx)</span>
                <input
                  type="file"
                  accept=".json,.csv,.xlsx"
                  onChange={(e) => handleFileChange('statistics', e.target.files)}
                />
              </label>
              <label className="form-field">
                <span>alerts (alerts/alerts.geojson)</span>
                <input
                  type="file"
                  accept=".geojson,.json"
                  onChange={(e) => handleFileChange('alerts', e.target.files)}
                />
              </label>
              <label className="form-field">
                <span>processingReport (summary.json)</span>
                <input
                  type="file"
                  accept=".json"
                  onChange={(e) => handleFileChange('processingReport', e.target.files)}
                />
              </label>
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

            <button type="submit" className="btn btn-primary" disabled={uploading || isDemo}>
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
                  <strong>{s.surveyCode}</strong>{' '}
                  {s.demoLabel && (
                    <span style={{ color: '#b45309', fontSize: '0.78rem', fontWeight: 600 }}>[DEMO]</span>
                  )}
                </td>
                <td>{s.plotName || '—'}</td>
                <td>{formatDateTime(s.startedAt)}</td>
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
                      disabled={Boolean(s.demoLabel) || isDemo}
                      onClick={() => openUploadPanel(s)}
                    >
                      {s.processingStatus === 'COMPLETED' ? 'Upload lại' : 'Upload kết quả'}
                    </button>
                    <button
                      type="button"
                      className="btn btn-sm"
                      disabled={Boolean(s.demoLabel) || isDemo || loadingResults}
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
                      disabled={Boolean(s.demoLabel) || isDemo || s.processingStatus === 'COMPLETED'}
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
        <div className="card" style={{ marginTop: 20 }}>
          <div className="page-header" style={{ marginBottom: 10 }}>
            <h3 style={{ margin: 0 }}>
              Chi tiết kết quả Survey: <code>{selectedResults.surveyCode}</code>
            </h3>
            <button type="button" className="btn" onClick={() => setSelectedResults(null)}>
              Đóng
            </button>
          </div>

          <div className="survey-status-bar">
            <span>
              <strong>Plot:</strong> {selectedResults.plotName}
            </span>
            <span>
              <strong>Trạng thái:</strong> {selectedResults.processingStatus}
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
              <table className="data-table">
                <thead>
                  <tr>
                    <th>Unit Code</th>
                    <th>Chỉ số</th>
                    <th>Mean</th>
                    <th>Median</th>
                    <th>Std</th>
                    <th>Min / Max</th>
                    <th>Pixel</th>
                  </tr>
                </thead>
                <tbody>
                  {selectedResults.indexValues.slice(0, 20).map((iv) => (
                    <tr key={iv.id}>
                      <td><code>{iv.unitCode}</code></td>
                      <td>{iv.indexName}</td>
                      <td>{iv.meanValue != null ? iv.meanValue.toFixed(4) : '—'}</td>
                      <td>{iv.medianValue != null ? iv.medianValue.toFixed(4) : '—'}</td>
                      <td>{iv.stdValue != null ? iv.stdValue.toFixed(4) : '—'}</td>
                      <td>
                        {iv.minValue != null ? iv.minValue.toFixed(3) : '—'} /{' '}
                        {iv.maxValue != null ? iv.maxValue.toFixed(3) : '—'}
                      </td>
                      <td>{iv.pixelCount ?? '—'}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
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
      )}
    </div>
  );
}
