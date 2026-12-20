
import { useEffect, useMemo, useState } from 'react';
import AgriMapContainer from './AgriMapContainer';
import VectorFeatureLayer from './VectorFeatureLayer';
import OrthomosaicLayer, { resolveOrthomosaicSource } from './OrthomosaicLayer';
import { surveyService } from '../../services/surveyService';
import { alertService } from '../../services/alertService';

/**
 * SurveyMapPanel - Encapsulated map view for a single survey.
 *
 * Used both in single-survey mode and side-by-side comparison mode.
 * Each panel owns its survey data loading, alert GeoJSON fetching,
 * alert list, and focus-target state so panels can be composed
 * independently (e.g. two panels side by side, each flying to its own alerts).
 *
 * Props:
 *   surveyId      - id of the survey to display (empty string => empty panel)
 *   plot          - plot object (for boundary bounds & orthomosaic fallback)
 *   label         - 'A' | 'B' - badge shown on the panel header
 *   opacity       - orthomosaic opacity (0..1)
 *   showPlots       - render plot boundary layer
 *   showOrthomosaic - render orthomosaic/preview layer
 *   showAlerts      - render alert layer
 *   focusTarget   - external focus target {id, alertCode, bounds, center, tick}
 *   onFocusChange - callback (focusTarget) => void when user jumps to an alert
 *   timeline      - optional React node (discrete time slider) rendered between
 *                   the panel header and the map (compare mode)
 *   panelClass    - extra CSS class for the panel wrapper
 */
export default function SurveyMapPanel({
  surveyId = '',
  plot = null,
  label = 'A',
  opacity = 0.85,
  showPlots = true,
  showOrthomosaic = true,
  showAlerts = true,
  focusTarget = null,
  onFocusChange = () => {},
  onSurveyReady = () => {},
  onMapReady = () => {},
  timeline = null,
  panelClass = '',
}) {
  const [survey, setSurvey] = useState(null);
  const [alertsGeoJson, setAlertsGeoJson] = useState(null);
  const [surveyAlerts, setSurveyAlerts] = useState([]);
  const [errorMsg, setErrorMsg] = useState('');
  const [internalFocusTarget, setInternalFocusTarget] = useState(focusTarget);

  // Mirror external focusTarget into internal state (so AgriMapContainer reacts)
  useEffect(() => {
    setInternalFocusTarget(focusTarget);
  }, [focusTarget]);

  // Load survey metadata, full results (for orthoPreviewUrl/bounds), and alerts when surveyId changes
  useEffect(() => {
    let cancelled = false;

    if (!surveyId) {
      setSurvey(null);
      setAlertsGeoJson(null);
      setSurveyAlerts([]);
      setErrorMsg('');
      return () => {
        cancelled = true;
      };
    }

    setErrorMsg('');
    Promise.all([
      surveyService.getById(surveyId),
      surveyService.getResults(surveyId).catch(() => null),
    ])
      .then(async ([meta, results]) => {
        if (cancelled) return;
        const merged = results ? { ...meta, ...results } : meta;
        setSurvey(merged);
        onSurveyReady(merged);

        if (results?.alertsDownloadUrl) {
          try {
            const geojson = await surveyService.getAlertsGeoJson(surveyId);
            if (!cancelled) setAlertsGeoJson(geojson);
          } catch {
            if (!cancelled) setAlertsGeoJson(null);
          }
        } else {
          setAlertsGeoJson(null);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setSurvey(null);
          setAlertsGeoJson(null);
          setErrorMsg(err.message || 'Không thể tải dữ liệu đợt khảo sát.');
          onSurveyReady(null);
        }
      });

    alertService
      .list({ surveyId: surveyId, size: 50 })
      .then((res) => {
        if (!cancelled) {
          setSurveyAlerts(res.items || []);
        }
      })
      .catch(() => {
        if (!cancelled) setSurveyAlerts([]);
      });

    return () => {
      cancelled = true;
    };
  }, [surveyId]);

  const selectedSurvey = survey;
  const isSyntheticDemo = Boolean(selectedSurvey?.syntheticDemo);

  const orthomosaicSource = useMemo(
    () => (selectedSurvey ? resolveOrthomosaicSource(selectedSurvey, plot) : null),
    [selectedSurvey, plot]
  );

  const visiblePlots = plot ? [plot] : [];

  const isPreviewOnly = Boolean(
    orthomosaicSource && !orthomosaicSource.isDemo && !isSyntheticDemo && orthomosaicSource.preview
  );
  const orthoStatus = isSyntheticDemo
    ? 'DEMO'
    : orthomosaicSource && !orthomosaicSource.isDemo
      ? isPreviewOnly ? 'PREVIEW' : 'LIVE'
      : 'NONE';
  const alertsStatus = isSyntheticDemo
    ? 'DEMO'
    : alertsGeoJson
      ? 'LIVE'
      : 'NONE';

  const handleAlertJump = (alert) => {
    const next = {
      id: alert.id,
      alertCode: alert.alertCode,
      bounds: alert.bounds,
      center: alert.center,
      tick: Date.now(),
    };
    setInternalFocusTarget(next);
    onFocusChange(next);
  };

  return (
    <div className={`survey-map-panel ${panelClass}`}>
      {/* Panel header */}
      <div className="panel-header">
        <span className={`panel-label ${label === 'A' ? 'label-a' : 'label-b'}`}>
          Đợt {label}
        </span>
        {selectedSurvey && (
          <>
            <strong className="panel-survey-code">{selectedSurvey.surveyCode}</strong>
            <span className={`badge-inline ${orthoStatus === 'LIVE' ? 'live' : orthoStatus === 'PREVIEW' ? 'preview' : orthoStatus === 'NONE' ? 'none' : 'demo'}`}>
              {orthoStatus === 'LIVE' ? 'LIVE' : orthoStatus === 'PREVIEW' ? 'XEM TRƯỚC' : orthoStatus === 'NONE' ? 'CHƯA CÓ' : 'DEMO'}
            </span>
          </>
        )}
      </div>

      {errorMsg && (
        <div className="demo-banner" style={{ background: '#fee2e2', borderColor: '#ef4444', color: '#991b1b', marginBottom: 8 }}>
          {errorMsg}
        </div>
      )}

      {/* Optional per-panel discrete time slider (compare mode) */}
      {timeline}

      <AgriMapContainer
        plots={visiblePlots}
        focusBounds={selectedSurvey?.orthomosaicBounds || null}
        focusTarget={internalFocusTarget}
        onMapReady={onMapReady}
      >
        <OrthomosaicLayer
          visible={showOrthomosaic}
          survey={selectedSurvey}
          plot={plot}
          opacity={opacity}
          processingStatus={selectedSurvey?.processingStatus || null}
        />
        <VectorFeatureLayer
          plots={visiblePlots}
          alertsGeoJson={alertsGeoJson}
          isSyntheticDemo={isSyntheticDemo}
          surveyId={surveyId}
          focusedAlertCode={internalFocusTarget?.alertCode || null}
          focusTick={internalFocusTarget?.tick || 0}
          showPlots={showPlots}
          showAlerts={showAlerts}
        />
      </AgriMapContainer>

      {/* Survey status bar */}
      {selectedSurvey && (
        <div className="panel-status-bar">
          <span>
            <strong>Trạng thái xử lý:</strong> {selectedSurvey.processingStatus}
          </span>
          <span>
            <strong>Lớp ảnh:</strong>{' '}
            {orthomosaicSource && !orthomosaicSource.isDemo
              ? isSyntheticDemo ? 'Đang hiển thị từ Server (DEMO/MOCK)'
                : isPreviewOnly ? 'Xem trước (PREVIEW)'
                : 'Đang hiển thị từ Server (LIVE)'
              : 'Chưa có file ảnh từ Server'}
          </span>
          <span>
            <strong>Cảnh báo:</strong> {surveyAlerts.length}
          </span>
        </div>
      )}

      {/* Alert list */}
      <div className="panel-alerts">
        <div className="panel-alerts-header">
          <strong>Cảnh báo — Đợt {label}</strong> ({surveyAlerts.length})
          {internalFocusTarget?.alertCode && (
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => {
                setInternalFocusTarget(null);
                onFocusChange(null);
              }}
            >
              Xem toàn bộ
            </button>
          )}
        </div>
        <table className="data-table compact-table">
          <thead>
            <tr>
              <th>Mã cảnh báo</th>
              <th>Ô lưới</th>
              <th>Chỉ số</th>
              <th>Mức độ</th>
              <th>Ưu tiên</th>
              <th>Trạng thái</th>
              <th>Hành động</th>
            </tr>
          </thead>
          <tbody>
            {surveyAlerts.length === 0 ? (
              <tr>
                <td colSpan={7} style={{ textAlign: 'center', color: '#6b7280' }}>
                  Đợt khảo sát này chưa có cảnh báo nào.
                </td>
              </tr>
            ) : (
              surveyAlerts.map((alert) => {
                const sev = (alert.severity || 'low').toLowerCase();
                const isSelected = internalFocusTarget?.alertCode === alert.alertCode;
                return (
                  <tr
                    key={alert.id}
                    className={`clickable-row ${isSelected ? 'row-selected' : ''}`}
                    onClick={() => handleAlertJump(alert)}
                  >
                    <td>
                      <strong>{alert.alertCode}</strong>
                      {alert.reason && (
                        <div style={{ fontSize: '0.78rem', color: '#6b7280' }}>{alert.reason}</div>
                      )}
                    </td>
                    <td>
                      <code>{alert.unitCode}</code>
                      {alert.center?.[0] != null && alert.center?.[1] != null ? (
                        <>
                          <div style={{ fontSize: '0.75rem', color: '#6b7280', marginTop: 2 }}>
                            Kinh độ {alert.center[1].toFixed(5)}
                          </div>
                          <div style={{ fontSize: '0.75rem', color: '#6b7280', marginTop: 2 }}>
                            Vĩ độ {alert.center[0].toFixed(5)}
                          </div>
                        </>
                      ) : (
                        <div style={{ fontSize: '0.75rem', color: '#9ca3af', marginTop: 2 }}>
                          Chưa xác định vị trí
                        </div>
                      )}
                    </td>
                    <td>
                      <b>{alert.indexName}</b>:{' '}
                      {alert.observedValue != null ? Number(alert.observedValue).toFixed(3) : '—'}
                    </td>
                    <td>
                      <span className={`severity-badge ${sev}`}>{sev.toUpperCase()}</span>
                    </td>
                    <td>{alert.priorityScore != null ? Number(alert.priorityScore).toFixed(1) : '—'}</td>
                    <td>{alert.status}</td>
                    <td>
                      <button
                        type="button"
                        className="btn btn-primary btn-sm"
                        onClick={(e) => {
                          e.stopPropagation();
                          handleAlertJump(alert);
                        }}
                      >
                        Nhảy tới vị trí
                      </button>
                    </td>
                  </tr>
                );
              })
            )}
          </tbody>
        </table>
      </div>
    </div>
  );
}
