import { useEffect, useMemo, useState } from 'react';
import { useLocation, useSearchParams } from 'react-router-dom';
import AgriMapContainer from '../../components/map/AgriMapContainer';
import VectorFeatureLayer from '../../components/map/VectorFeatureLayer';
import OrthomosaicLayer, { resolveOrthomosaicSource } from '../../components/map/OrthomosaicLayer';
import MapLayerControl from '../../components/map/MapLayerControl';
import { plotService } from '../../services/plotService';
import { surveyService } from '../../services/surveyService';
import { alertService } from '../../services/alertService';

export default function MapPage() {
  const [searchParams] = useSearchParams();
  const location = useLocation();
  const initialPlotId = searchParams.get('plotId') || '';
  const initialSurveyId = searchParams.get('surveyId') || '';
  const initialAlertId = searchParams.get('alertId') || '';
  const focusUnitLat = searchParams.get('unitLat') || null;
  const focusUnitLon = searchParams.get('unitLon') || null;
  const focusUnitCode = searchParams.get('unitCode') || null;
  const stateFocusAlert = location.state?.focusAlert || null;

  const [plots, setPlots] = useState([]);
  const [selectedPlotId, setSelectedPlotId] = useState(initialPlotId);
  const [surveys, setSurveys] = useState([]);
  const [selectedSurveyId, setSelectedSurveyId] = useState(initialSurveyId);
  const [surveyResults, setSurveyResults] = useState(null);
  const [alertsGeoJson, setAlertsGeoJson] = useState(null);
  const [surveyAlerts, setSurveyAlerts] = useState([]);
  const initialFocusUnit =
    focusUnitLat != null && focusUnitLon != null
      ? {
          id: `unit-${focusUnitCode || ''}`,
          alertCode: focusUnitCode ? `Ô lưới ${focusUnitCode}` : 'Ô lưới',
          bounds: null,
          center: [parseFloat(focusUnitLat), parseFloat(focusUnitLon)],
          tick: Date.now(),
        }
      : null;

  const [focusTarget, setFocusTarget] = useState(
    stateFocusAlert
      ? {
          id: stateFocusAlert.id,
          alertCode: stateFocusAlert.alertCode,
          bounds: stateFocusAlert.bounds,
          center: stateFocusAlert.center,
          tick: Date.now(),
        }
      : initialFocusUnit
  );
  const [isDemo, setIsDemo] = useState(false);

  const [layers, setLayers] = useState({
    plots: true,
    orthomosaic: true,
    alerts: true,
  });
  const [orthomosaicOpacity, setOrthomosaicOpacity] = useState(0.85);

  useEffect(() => {
    plotService.list({ size: 50 }).then((res) => {
      setPlots(res.items);
      setIsDemo(res.isDemo);
      if (res.items.length > 0) {
        const hasRequested = initialPlotId && res.items.some((p) => p.id === initialPlotId);
        setSelectedPlotId(hasRequested ? initialPlotId : res.items[0].id);
      }
    });
  }, [initialPlotId]);

  useEffect(() => {
    if (!selectedPlotId) {
      setSurveys([]);
      setSelectedSurveyId('');
      return;
    }
    surveyService.listByPlot(selectedPlotId).then((res) => {
      setSurveys(res.items);
      const hasRequestedSurvey =
        initialSurveyId && res.items.some((s) => s.id === initialSurveyId);
      setSelectedSurveyId(hasRequestedSurvey ? initialSurveyId : res.items[0]?.id || '');
    });
  }, [selectedPlotId, initialSurveyId]);

  useEffect(() => {
    let cancelled = false;
    if (!selectedSurveyId || selectedSurveyId.startsWith('demo-')) {
      setSurveyResults(null);
      setAlertsGeoJson(null);
      alertService.list({ size: 50 }).then((res) => {
        if (!cancelled) {
          setSurveyAlerts(res.items);
        }
      });
      return () => {
        cancelled = true;
      };
    }

    surveyService.getResults(selectedSurveyId).then(async (res) => {
      if (cancelled) return;
      setSurveyResults(res);
      if (res?.alertsDownloadUrl) {
        const geojson = await surveyService.getAlertsGeoJson(selectedSurveyId);
        if (!cancelled) {
          setAlertsGeoJson(geojson);
        }
      } else {
        setAlertsGeoJson(null);
      }
    });

    alertService.list({ surveyId: selectedSurveyId, size: 50 }).then((res) => {
      if (cancelled) return;
      setSurveyAlerts(res.items);
      if (initialAlertId && !stateFocusAlert) {
        const matched = res.items.find((a) => a.id === initialAlertId);
        if (matched) {
          setFocusTarget({
            id: matched.id,
            alertCode: matched.alertCode,
            bounds: matched.bounds,
            center: matched.center,
            tick: Date.now(),
          });
        }
      }
    });

    return () => {
      cancelled = true;
    };
  }, [selectedSurveyId, initialAlertId, stateFocusAlert]);

  const selectedPlot = useMemo(
    () => plots.find((p) => p.id === selectedPlotId) || null,
    [plots, selectedPlotId]
  );

  const selectedSurvey = useMemo(() => {
    const base = surveys.find((s) => s.id === selectedSurveyId) || null;
    if (!base) return null;
    return surveyResults ? { ...base, ...surveyResults } : base;
  }, [surveys, selectedSurveyId, surveyResults]);

  const isSyntheticDemo = Boolean(selectedSurvey?.syntheticDemo);

  const orthomosaicSource = useMemo(
    () => resolveOrthomosaicSource(selectedSurvey, selectedPlot),
    [selectedSurvey, selectedPlot]
  );

  const visiblePlots = useMemo(
    () => (selectedPlot ? [selectedPlot] : plots),
    [selectedPlot, plots]
  );

  const handleToggleLayer = (key) => {
    setLayers((prev) => ({ ...prev, [key]: !prev[key] }));
  };

  const isPreviewOnly = Boolean(
    orthomosaicSource && !orthomosaicSource.isDemo && !isSyntheticDemo && orthomosaicSource.preview
  );
  const orthoStatus =
    orthomosaicSource && !orthomosaicSource.isDemo && !isSyntheticDemo
      ? isPreviewOnly
        ? 'PREVIEW'
        : 'LIVE'
      : 'DEMO';
  const alertsStatus = alertsGeoJson && !isSyntheticDemo ? 'LIVE' : 'DEMO';

  return (
    <div>
      <div className="page-header" style={{ flexWrap: 'wrap' }}>
        <div>
          <h2>Bản đồ giám sát &amp; Lớp ảnh Orthomosaic</h2>
          {isDemo && (
            <span style={{ color: '#b45309', fontWeight: 600, fontSize: '0.85rem' }}>
              Chế độ DEMO — chưa kết nối Backend
            </span>
          )}
          {!isDemo && isSyntheticDemo && (
            <span style={{ color: '#b45309', fontWeight: 600, fontSize: '0.85rem' }}>
              Dữ liệu thử nghiệm tổng hợp (DEMO/MOCK từ agriscan demo) — chỉ phục vụ kiểm thử tích hợp
            </span>
          )}
        </div>

        <div className="map-toolbar">
          <label className="toolbar-field">
            <span>Vùng trồng (Plot):</span>
            <select
              value={selectedPlotId}
              onChange={(e) => setSelectedPlotId(e.target.value)}
            >
              {plots.map((p) => (
                <option key={p.id} value={p.id}>
                  {p.name}
                </option>
              ))}
            </select>
          </label>

          <label className="toolbar-field">
            <span>Đợt khảo sát (Survey):</span>
            <select
              value={selectedSurveyId}
              onChange={(e) => setSelectedSurveyId(e.target.value)}
              disabled={surveys.length === 0}
            >
              {surveys.length === 0 ? (
                <option value="">Chưa có survey</option>
              ) : (
                surveys.map((s) => (
                  <option key={s.id} value={s.id}>
                    {s.surveyCode} ({s.processingStatus})
                  </option>
                ))
              )}
            </select>
          </label>
        </div>
      </div>

      {selectedSurvey && (
        <div className="survey-status-bar">
          <span>
            <strong>Survey:</strong> {selectedSurvey.surveyCode}{' '}
            {isSyntheticDemo && (
              <span className="badge-inline demo">[DEMO]</span>
            )}
          </span>
          <span>
            <strong>Phương thức:</strong> {selectedSurvey.acquisitionMethod || '—'}
          </span>
          <span>
            <strong>Trạng thái xử lý:</strong> {selectedSurvey.processingStatus}
          </span>
          <span>
            <strong>Lớp ảnh:</strong>{' '}
            {orthomosaicSource && !orthomosaicSource.isDemo
              ? isSyntheticDemo
                ? 'Đang hiển thị từ Server (DEMO/MOCK)'
                : isPreviewOnly
                  ? 'Xem ảnh xem trước (PREVIEW) — ảnh bản đồ đầy đủ chưa sẵn sàng'
                  : 'Đang hiển thị từ Server (LIVE)'
              : 'Chưa có file ảnh web từ Server — đang hiển thị lớp DEMO'}
          </span>
        </div>
      )}

      <div className="map-layout">
        <AgriMapContainer
          plots={visiblePlots}
          focusBounds={selectedSurvey?.orthomosaicBounds || null}
          focusTarget={focusTarget}
        >
          <OrthomosaicLayer
            visible={layers.orthomosaic}
            survey={selectedSurvey}
            plot={selectedPlot}
            opacity={orthomosaicOpacity}
          />
          <VectorFeatureLayer
            plots={visiblePlots}
            alertsGeoJson={alertsGeoJson}
            isSyntheticDemo={isSyntheticDemo}
            surveyId={selectedSurvey?.id || 'demo'}
            focusedAlertCode={focusTarget?.alertCode || null}
            focusTick={focusTarget?.tick || 0}
            showPlots={layers.plots}
            showAlerts={layers.alerts}
          />
        </AgriMapContainer>

        <MapLayerControl
          layers={layers}
          onToggle={handleToggleLayer}
          orthomosaicOpacity={orthomosaicOpacity}
          onOpacityChange={setOrthomosaicOpacity}
          orthomosaicStatus={orthoStatus}
          alertsStatus={alertsStatus}
        />
      </div>

      <div className="card" style={{ marginTop: 16 }}>
        <div className="page-header" style={{ marginBottom: 10 }}>
          <h3>Danh sách cảnh báo của đợt khảo sát ({surveyAlerts.length})</h3>
          {focusTarget?.alertCode && (
            <button
              type="button"
              className="btn btn-sm"
              onClick={() => setFocusTarget(null)}
            >
              Xem toàn bộ vùng khảo sát
            </button>
          )}
        </div>
        <table className="data-table">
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
                const isSelected = focusTarget?.alertCode === alert.alertCode;
                return (
                  <tr
                    key={alert.id}
                    className={`clickable-row ${isSelected ? 'row-selected' : ''}`}
                    onClick={() => {
                      setLayers((prev) => ({ ...prev, alerts: true }));
                      setFocusTarget({
                        id: alert.id,
                        alertCode: alert.alertCode,
                        bounds: alert.bounds,
                        center: alert.center,
                        tick: Date.now(),
                      });
                    }}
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
                        <div style={{ fontSize: '0.75rem', color: '#9ca3af', marginTop: 2 }}>Chưa xác định vị trí</div>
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
                          setLayers((prev) => ({ ...prev, alerts: true }));
                          setFocusTarget({
                            id: alert.id,
                            alertCode: alert.alertCode,
                            bounds: alert.bounds,
                            center: alert.center,
                            tick: Date.now(),
                          });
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
