import { useEffect, useMemo, useState, useCallback } from 'react';
import { useLocation, useSearchParams, useNavigate } from 'react-router-dom';
import AgriMapContainer from '../../components/map/AgriMapContainer';
import VectorFeatureLayer from '../../components/map/VectorFeatureLayer';
import OrthomosaicLayer, { resolveOrthomosaicSource } from '../../components/map/OrthomosaicLayer';
import MapLayerControl from '../../components/map/MapLayerControl';
import SurveyMapPanel from '../../components/map/SurveyMapPanel';
import useMapSync from '../../components/map/useMapSync';
import { plotService } from '../../services/plotService';
import { surveyService } from '../../services/surveyService';
import { alertService } from '../../services/alertService';

const MODE_SINGLE = 'single';
const MODE_COMPARE = 'compare';

export default function MapPage() {
  const [searchParams] = useSearchParams();
  const location = useLocation();
  const navigate = useNavigate();

  const initialPlotId = searchParams.get('plotId') || '';
  const initialSurveyId = searchParams.get('surveyId') || '';
  const initialAlertId = searchParams.get('alertId') || '';
  const initialMode = searchParams.get('mode') || MODE_SINGLE;
  const initialSurveyA = searchParams.get('surveyA') || '';
  const initialSurveyB = searchParams.get('surveyB') || '';
  const initialTimeA = searchParams.get('timeA') || '';
  const initialTimeB = searchParams.get('timeB') || '';
  const focusUnitLat = searchParams.get('unitLat') || null;
  const focusUnitLon = searchParams.get('unitLon') || null;
  const focusUnitCode = searchParams.get('unitCode') || null;
  const stateFocusAlert = location.state?.focusAlert || null;

  const [plots, setPlots] = useState([]);
  const [selectedPlotId, setSelectedPlotId] = useState(initialPlotId);
  const [surveys, setSurveys] = useState([]);
  // Single-survey mode state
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
  const [apiError, setApiError] = useState('');

  const [layers, setLayers] = useState({
    plots: true,
    orthomosaic: true,
    alerts: true,
  });
  const [orthomosaicOpacity, setOrthomosaicOpacity] = useState(0.85);

  // Comparison mode state
  const [mode, setMode] = useState(initialMode);
  const [surveyAId, setSurveyAId] = useState(initialSurveyA);
  const [surveyBId, setSurveyBId] = useState(initialSurveyB);
  // Independent per-panel time positions (ms since epoch) — each panel's slider
  // can be dragged to a different time point.
  const [timeA, setTimeA] = useState(initialTimeA ? Number(initialTimeA) : null);
  const [timeB, setTimeB] = useState(initialTimeB ? Number(initialTimeB) : null);
  // Full merged survey metadata+results from compare panels (for accurate layer badges & camera check).
  const [readySurveyA, setReadySurveyA] = useState(null);
  const [readySurveyB, setReadySurveyB] = useState(null);
  const cameraFilterA = readySurveyA?.cameraFilter || null;
  const cameraFilterB = readySurveyB?.cameraFilter || null;
  // Leaflet map instances for pan/zoom sync in compare mode.
  const [mapSingle, setMapSingle] = useState(null);
  const [mapA, setMapA] = useState(null);
  const [mapB, setMapB] = useState(null);

  // Wire pan/zoom sync between the two compare maps unconditionally (Rules of Hooks).
  // useMapSync returns null when either map is missing, safe to call every render.
  useMapSync(mapA, mapB);

  // Leaflet caches its container size at init. Whenever the shell is resized
  // (sidebar collapse/expand or window resize) re-measure every live map
  // instance — single view and both compare panels — so tiles render crisply
  // and never appear grey or shifted.
  const resizeMaps = useCallback(() => {
    setTimeout(() => {
      mapSingle?.invalidateSize?.();
      mapA?.invalidateSize?.();
      mapB?.invalidateSize?.();
    }, 120);
  }, [mapSingle, mapA, mapB]);

  useEffect(() => {
    if (mode !== MODE_COMPARE || !mapA || !mapB) return;
    const t = setTimeout(() => {
      mapA.invalidateSize();
      mapB.invalidateSize();
    }, 150);
    return () => clearTimeout(t);
  }, [mode, mapA, mapB]);

  useEffect(() => {
    window.addEventListener('agriscan:resize', resizeMaps);
    window.addEventListener('resize', resizeMaps);
    return () => {
      window.removeEventListener('agriscan:resize', resizeMaps);
      window.removeEventListener('resize', resizeMaps);
    };
  }, [resizeMaps]);

  useEffect(() => {
    setApiError('');
    plotService
      .list({ size: 50 })
      .then((res) => {
        setPlots(res.items);
        setIsDemo(res.isDemo);
        if (res.items.length > 0) {
          const hasRequested = initialPlotId && res.items.some((p) => p.id === initialPlotId);
          setSelectedPlotId(hasRequested ? initialPlotId : res.items[0].id);
        }
      })
      .catch((err) => {
        setApiError(err.message || 'Không thể tải danh sách vùng trồng từ Backend.');
      });
  }, [initialPlotId]);

  useEffect(() => {
    if (!selectedPlotId) {
      setSurveys([]);
      setSelectedSurveyId('');
      setSurveyAId('');
      setSurveyBId('');
      return;
    }
    surveyService
      .listByPlot(selectedPlotId)
      .then((res) => {
        setSurveys(res.items);
        const hasRequestedSurvey =
          initialSurveyId && res.items.some((s) => s.id === initialSurveyId);
        setSelectedSurveyId(hasRequestedSurvey ? initialSurveyId : res.items[0]?.id || '');
        // Pre-fill comparison selectors with two distinct surveys (oldest A vs newest B, or respecting URL params).
        const orderedAsc = [...res.items].sort(
          (a, b) => new Date(a.startedAt || 0) - new Date(b.startedAt || 0)
        );
        const validA = initialSurveyA && res.items.some((s) => s.id === initialSurveyA)
          ? initialSurveyA
          : (orderedAsc[0]?.id || '');
        const fallbackB = orderedAsc.find((s) => s.id !== validA)?.id || orderedAsc[orderedAsc.length - 1]?.id || '';
        const validB = initialSurveyB && res.items.some((s) => s.id === initialSurveyB)
          ? initialSurveyB
          : fallbackB;
        setSurveyAId(validA);
        setSurveyBId(validB);
      })
      .catch((err) => {
        setSurveys([]);
        setApiError(err.message || 'Không thể tải danh sách đợt khảo sát.');
      });
  }, [selectedPlotId, initialSurveyId, initialSurveyA, initialSurveyB]);

  // Single-survey data loading
  useEffect(() => {
    let cancelled = false;
    if (!selectedSurveyId) {
      setSurveyResults(null);
      setAlertsGeoJson(null);
      setSurveyAlerts([]);
      return () => {
        cancelled = true;
      };
    }

    surveyService
      .getResults(selectedSurveyId)
      .then(async (res) => {
        if (cancelled) return;
        setSurveyResults(res);
        if (res?.alertsDownloadUrl) {
          try {
            const geojson = await surveyService.getAlertsGeoJson(selectedSurveyId);
            if (!cancelled) {
              setAlertsGeoJson(geojson);
            }
          } catch {
            if (!cancelled) setAlertsGeoJson(null);
          }
        } else {
          setAlertsGeoJson(null);
        }
      })
      .catch((err) => {
        if (!cancelled) {
          setSurveyResults(null);
          setAlertsGeoJson(null);
          setApiError(err.message || 'Không thể tải kết quả bản đồ của đợt khảo sát.');
        }
      });

    alertService
      .list({ surveyId: selectedSurveyId, size: 50 })
      .then((res) => {
        if (!cancelled) {
          setSurveyAlerts(res.items || []);
          if (initialAlertId && !stateFocusAlert) {
            const matched = (res.items || []).find((a) => a.id === initialAlertId);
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
        }
      })
      .catch(() => {
        if (!cancelled) setSurveyAlerts([]);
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
    setLayers((prev) => ({ ...prev, [key]: !prev[key]}));
  };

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

  /* ------------------------------------------------------------------ */
  /* Time extent + per-survey-at-time helpers (shared by both modes)    */
  /* ------------------------------------------------------------------ */

  const timeExtent = useMemo(() => {
    const starts = surveys
      .map((s) => s.startedAt)
      .filter(Boolean)
      .map((d) => new Date(d).getTime());
    const ends = surveys
      .map((s) => s.endedAt)
      .filter(Boolean)
      .map((d) => new Date(d).getTime());
    if (!starts.length || !ends.length) return { min: null, max: null };
    return {
      min: new Date(Math.min(...starts)),
      max: new Date(Math.max(...ends)),
    };
  }, [surveys]);

  // Survey whose [startedAt, endedAt] contains time t; falls back to nearest by start.
  const surveyAtTime = useMemo(
    () => (t) => {
      if (!timeExtent.min || !timeExtent.max) return null;
      const covering = surveys.find((s) => {
        const start = s.startedAt ? new Date(s.startedAt).getTime() : -Infinity;
        const end = s.endedAt ? new Date(s.endedAt).getTime() : Infinity;
        return start <= t && t <= end;
      });
      if (covering) return covering;
      return (
        [...surveys]
          .sort(
            (a, b) =>
              Math.abs((a.startedAt ? new Date(a.startedAt).getTime() : 0) - t) -
              Math.abs((b.startedAt ? new Date(b.startedAt).getTime() : 0) - t)
          )[0] || null
      );
    },
    [surveys, timeExtent.min, timeExtent.max]
  );

  // Discrete timeline (single mode): surveys ordered oldest → newest so the
  // slider indexes exact survey marks instead of floating between timestamps.
  const sortedSurveysAsc = useMemo(
    () =>
      [...surveys].sort(
        (a, b) => new Date(a.startedAt || 0) - new Date(b.startedAt || 0)
      ),
    [surveys]
  );

  const selectSingleSurvey = useCallback(
    (index) => {
      if (sortedSurveysAsc.length === 0) return;
      const clamped = Math.max(0, Math.min(index, sortedSurveysAsc.length - 1));
      const s = sortedSurveysAsc[clamped];
      if (!s) return;
      setSelectedSurveyId(s.id);
      const t = s.startedAt ? new Date(s.startedAt).getTime() : null;
      if (t != null) setTimeA(t);
    },
    [sortedSurveysAsc]
  );


  useEffect(() => {
    if (!timeExtent.min || !timeExtent.max || surveys.length === 0) return;
    const latestMs = timeExtent.max.getTime();
    if (mode === MODE_COMPARE) {
      if (timeA == null) setTimeA(latestMs);
      if (timeB == null) setTimeB(latestMs);
    } else {
      if (timeA == null) setTimeA(latestMs);
    }
  }, [timeExtent.min, timeExtent.max, surveys, mode]);

  const activeSurveysAt = useCallback(
    (t) => {
      if (!t) return surveys;
      const ms = new Date(t).getTime();
      return surveys.filter((s) => {
        const start = s.startedAt ? new Date(s.startedAt).getTime() : -Infinity;
        const end = s.endedAt ? new Date(s.endedAt).getTime() : Infinity;
        return start <= ms && ms <= end;
      });
    },
    [surveys]
  );

  const fmtDateTime = useCallback(
    (iso) => {
      if (!iso) return '—';
      return new Date(iso).toLocaleString('vi-VN', {
        day: '2-digit',
        month: '2-digit',
        year: 'numeric',
        hour: '2-digit',
        minute: '2-digit',
      });
    },
    []
  );

  const fmtDate = useCallback(
    (iso) => {
      if (!iso) return '—';
      return new Date(iso).toLocaleDateString('vi-VN', {
        day: '2-digit',
        month: '2-digit',
        year: 'numeric',
      });
    },
    []
  );

  const fmtDateTimeCompact = useCallback(
    (iso) => {
      if (!iso) return '';
      const d = new Date(iso);
      if (Number.isNaN(d.getTime())) return '';
      const time = d.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
      const date = d.toLocaleDateString('vi-VN', {
        day: '2-digit',
        month: '2-digit',
        year: 'numeric',
      });
      return `${time} ${date}`;
    },
    []
  );

  const selectedIndex = sortedSurveysAsc.findIndex((s) => s.id === selectedSurveyId);
  const timelineSelected = selectedIndex >= 0 ? sortedSurveysAsc[selectedIndex] : null;

  const pushCompareUrl = useCallback(
    (aId, bId, tA, tB) => {
      const params = new URLSearchParams();
      params.set('mode', MODE_COMPARE);
      if (selectedPlotId) params.set('plotId', selectedPlotId);
      if (aId) params.set('surveyA', aId);
      if (bId) params.set('surveyB', bId);
      if (tA != null) params.set('timeA', String(tA));
      if (tB != null) params.set('timeB', String(tB));
      navigate(`?${params.toString()}`);
    },
    [navigate, selectedPlotId]
  );

  const setSingleMode = useCallback(() => {
    const params = new URLSearchParams();
    params.set('mode', MODE_SINGLE);
    if (selectedPlotId) params.set('plotId', selectedPlotId);
    if (selectedSurveyId) params.set('surveyId', selectedSurveyId);
    navigate(`?${params.toString()}`);
    setMode(MODE_SINGLE);
  }, [navigate, selectedPlotId, selectedSurveyId]);

  const handleCompareSurveyChange = useCallback(
    (panel, surveyId, timeMs) => {
      if (panel === 'A') {
        setSurveyAId(surveyId);
        setTimeA(timeMs);
        pushCompareUrl(surveyId, surveyBId, timeMs, timeB);
      } else {
        setSurveyBId(surveyId);
        setTimeB(timeMs);
        pushCompareUrl(surveyAId, surveyId, timeA, timeMs);
      }
    },
    [surveyAId, surveyBId, timeA, timeB, pushCompareUrl]
  );

  /* ------------------------------------------------------------------ */
  /* Render                                                             */
  /* ------------------------------------------------------------------ */

  const demoNotice = isDemo ? (
    <span style={{ color: '#b45309', fontWeight: 600, fontSize: '0.85rem' }}>
      Chế độ DEMO — chưa kết nối Backend
    </span>
  ) : !isDemo && isSyntheticDemo ? (
    <span style={{ color: '#b45309', fontWeight: 600, fontSize: '0.85rem' }}>
      Dữ liệu thử nghiệm tổng hợp (DEMO/MOCK từ agriscan demo) — chỉ phục vụ kiểm thử tích hợp
    </span>
  ) : null;

  const canCompare = surveys.length >= 2;

  if (mode === MODE_COMPARE) {
    if (!canCompare) {
      return (
        <div>
          <div className="page-header" style={{ flexWrap: 'wrap', gap: 12, alignItems: 'center' }}>
            <div>
              <h2>So sánh hai đợt khảo sát cạnh nhau</h2>
              {demoNotice}
            </div>
            <div className="map-toolbar" style={{ gap: 8 }}>
              <button type="button" className="btn btn-primary" onClick={setSingleMode}>
                ← Quay lại xem đơn lẻ
              </button>
            </div>
          </div>
          <div className="card" style={{ marginBottom: 12, color: '#6b7280' }}>
            Vùng trồng này chỉ có <strong>{surveys.length}</strong> đợt khảo sát. Cần ít nhất
            2 đợt để bật chế độ so sánh.
          </div>
        </div>
      );
    }

    const surveyA = readySurveyA || surveys.find((s) => s.id === surveyAId) || null;
    const surveyB = readySurveyB || surveys.find((s) => s.id === surveyBId) || null;

    const cameraMismatch =
      cameraFilterA && cameraFilterB && cameraFilterA !== cameraFilterB;

    // Layer statuses for the compare view (both panels share one `layers`
    // state, so one MapLayerControl drives both maps at once).
    const compareIsSynthetic = [surveyA, surveyB].some((s) => Boolean(s?.syntheticDemo));
    const hasOrthoA = Boolean(surveyA?.orthoPreviewUrl || surveyA?.orthomosaicUrl || surveyA?.ndviPreviewUrl || surveyA?.orthoPreviewPath);
    const hasOrthoB = Boolean(surveyB?.orthoPreviewUrl || surveyB?.orthomosaicUrl || surveyB?.ndviPreviewUrl || surveyB?.orthoPreviewPath);
    const compareOrthoStatus = compareIsSynthetic
      ? 'DEMO'
      : hasOrthoA && hasOrthoB
        ? [surveyA, surveyB].some((s) => s?.orthoPreviewUrl || s?.orthoPreviewPath) ? 'PREVIEW' : 'LIVE'
        : 'NONE';
    const compareAlertsStatus = compareIsSynthetic
      ? 'DEMO'
      : [surveyA, surveyB].some((s) => Boolean(s?.alertsDownloadUrl) || s?.processingStatus === 'COMPLETED')
        ? 'LIVE'
        : 'NONE';

    return (
      <div>
        <div className="compare-sticky-header">
          <div className="page-header" style={{ flexWrap: 'wrap', gap: 12, alignItems: 'center' }}>
            <div>
              <h2>So sánh hai đợt khảo sát cạnh nhau</h2>
              <p style={{ margin: 0, fontSize: '0.9rem', color: '#6b7280' }}>
                Kéo thanh trượt trên mỗi bên để chọn thời điểm khác nhau, soi trực tiếp lớp ảnh
                orthomosaic và cảnh báo trên hai bản đồ đồng bộ pan/zoom.
              </p>
              {demoNotice}
            </div>
            <div className="map-toolbar" style={{ gap: 8 }}>
              <button type="button" className="btn btn-primary" onClick={setSingleMode}>
                ← Quay lại xem đơn lẻ
              </button>
            </div>
          </div>

          {/* Comparison toolbar: Plot picker + shared layer control. */}
          <div className="card">
            <div className="map-toolbar" style={{ gap: 12, alignItems: 'center', flexWrap: 'wrap' }}>
              <label className="toolbar-field">
                <span>Vùng trồng (Plot):</span>
                <select
                  value={selectedPlotId}
                  onChange={(e) => {
                    setSelectedPlotId(e.target.value);
                    setMode(MODE_COMPARE);
                  }}
                >
                  {plots.map((p) => (
                    <option key={p.id} value={p.id}>{p.name}</option>
                  ))}
                </select>
              </label>
            </div>

            {/* Bản điều khiển lớp bản đồ áp dụng đồng bộ lên cả 2 khung bản đồ Đợt A và Đợt B */}
            <MapLayerControl
              layers={layers}
              onToggle={handleToggleLayer}
              orthomosaicOpacity={orthomosaicOpacity}
              onOpacityChange={setOrthomosaicOpacity}
              orthomosaicStatus={compareOrthoStatus}
              alertsStatus={compareAlertsStatus}
              horizontal
            />
          </div>
        </div>

        {cameraMismatch && (
          <div className="card" style={{ marginBottom: 12, borderColor: '#fca5a5', background: '#fff5f5' }}>
            <span style={{ color: '#b91c1c', fontWeight: 600 }}>
              ⚠ Cảnh báo: hai đợt khảo sát đang sử dụng bộ lọc camera khác nhau
              ({cameraFilterA} vs {cameraFilterB}) — không thể so sánh trực tiếp chỉ số NDVI.
            </span>
          </div>
        )}

        {/* Two equal columns, each a self-contained block: header + discrete
            slider + map. Alerts stay in the full-width 2-col grid below so the
            table never squeezes a map column sideways. minmax(0, 1fr) + min-width:0
            keep the grid tracks from overflowing on narrow laptop screens. */}
        <div className="compare-container">
          <div className="compare-column">
            <SurveyMapPanel
              surveyId={surveyAId}
              plot={selectedPlot}
              opacity={orthomosaicOpacity}
              showPlots={layers.plots}
              showOrthomosaic={layers.orthomosaic}
              showAlerts={layers.alerts}
              label="A"
              panelClass="compare-panel-a"
              onMapReady={setMapA}
              onSurveyReady={setReadySurveyA}
              timeline={
                <SurveyTimelineSlider
                  surveys={sortedSurveysAsc}
                  selectedId={surveyAId}
                  onChange={(id, t) => handleCompareSurveyChange('A', id, t)}
                  accent="#1e40af"
                />
              }
            />
          </div>
          <div className="compare-column">
            <SurveyMapPanel
              surveyId={surveyBId}
              plot={selectedPlot}
              opacity={orthomosaicOpacity}
              showPlots={layers.plots}
              showOrthomosaic={layers.orthomosaic}
              showAlerts={layers.alerts}
              label="B"
              panelClass="compare-panel-b"
              onMapReady={setMapB}
              onSurveyReady={setReadySurveyB}
              timeline={
                <SurveyTimelineSlider
                  surveys={sortedSurveysAsc}
                  selectedId={surveyBId}
                  onChange={(id, t) => handleCompareSurveyChange('B', id, t)}
                  accent="#9d174d"
                />
              }
            />
          </div>
        </div>

        <div className="survey-status-bar" style={{ marginTop: 12 }}>
          <span>
            <strong>Chế độ:</strong> So sánh cạnh nhau (side-by-side)
          </span>
          <span>
            <strong>Góc nhìn:</strong> Đồng bộ pan/zoom hai bên
          </span>
          <span>
            <strong>Đợt A:</strong> {surveyA ? surveyA.surveyCode : '—'}
          </span>
          <span>
            <strong>Đợt B:</strong> {surveyB ? surveyB.surveyCode : '—'}
          </span>
        </div>
      </div>
    );
  }

  /* ================= SINGLE-SURVEY MODE (original behavior) ================= */
  return (
    <div>
      {apiError && (
        <div className="demo-banner" style={{ background: '#fee2e2', borderColor: '#ef4444', color: '#991b1b', marginBottom: 12 }}>
          {apiError}
        </div>
      )}
      <div className="page-header" style={{ flexWrap: 'wrap' }}>
        <div>
          <h2>Bản đồ giám sát &amp; Lớp ảnh Orthomosaic</h2>
          {demoNotice}
        </div>

        <div className="map-toolbar">
          <label className="toolbar-field">
            <span>Vùng trồng (Plot):</span>
            <select
              value={selectedPlotId}
              onChange={(e) => setSelectedPlotId(e.target.value)}
            >
              {plots.map((p) => (
                <option key={p.id} value={p.id}>{p.name}</option>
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

          {surveys.length > 1 && (
            <button
              type="button"
              className="btn btn-primary btn-sm"
              onClick={() => {
                const nextA = sortedSurveysAsc[0]?.id || selectedSurveyId || '';
                const nextB =
                  (selectedSurveyId && selectedSurveyId !== nextA
                    ? selectedSurveyId
                    : sortedSurveysAsc.find((s) => s.id !== nextA)?.id) || '';
                const tA = sortedSurveysAsc.find((s) => s.id === nextA)?.startedAt;
                const tB = sortedSurveysAsc.find((s) => s.id === nextB)?.startedAt;
                const msA = tA ? new Date(tA).getTime() : '';
                const msB = tB ? new Date(tB).getTime() : '';
                setSurveyAId(nextA);
                setSurveyBId(nextB);
                setTimeA(msA || null);
                setTimeB(msB || null);
                setMode(MODE_COMPARE);
                navigate(
                  `?mode=compare&plotId=${selectedPlotId || ''}&surveyA=${nextA}&surveyB=${nextB}&timeA=${msA}&timeB=${msB}`
                );
              }}
            >
              So sánh hai đợt
            </button>
          )}
        </div>
      </div>

      {/* Discrete timeline slider on its own full-width row (single mode).
          The thumb snaps to survey marks (index-based), never floats in gaps. */}
        <div style={{ marginBottom: 12 }}>
          <div style={{ display: 'flex', flexDirection: 'column', gap: 6 }}>
            <span style={{ fontWeight: 600, fontSize: '0.9rem', color: '#374151' }}>
              Thời gian khảo sát
            </span>
            <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
              {/* Prev arrow (Trước) */}
              <button
                type="button"
                className="btn btn-sm"
                style={{
                  border: '1px solid #d1d5db',
                  background: '#ffffff',
                  color: '#374151',
                  borderRadius: 6,
                  padding: '2px 10px',
                  fontSize: '0.9rem',
                  lineHeight: 1.4,
                }}
                aria-label="Đợt khảo sát trước"
                disabled={selectedIndex <= 0 || sortedSurveysAsc.length <= 1}
                onClick={() => selectSingleSurvey(selectedIndex - 1)}
              >
                ‹
              </button>

              <div style={{ flex: 1, minWidth: 0 }}>
                <input
                  type="range"
                  min={0}
                  max={Math.max(sortedSurveysAsc.length - 1, 0)}
                  step={1}
                  value={selectedIndex >= 0 ? selectedIndex : 0}
                  disabled={sortedSurveysAsc.length <= 1}
                  style={{ width: '100%', accentColor: '#16a34a', cursor: 'pointer' }}
                  onChange={(e) => selectSingleSurvey(Number(e.target.value))}
                />
                {/* Single info line: only the survey at the current thumb
                    position, aligned to the right end of the slider. */}
                <div
                  style={{
                    marginTop: 2,
                    textAlign: 'right',
                    fontSize: '0.78rem',
                    color: '#374151',
                    lineHeight: 1.35,
                  }}
                >
                  {timelineSelected ? (
                    <>
                      <strong style={{ color: '#15803d' }}>
                        {timelineSelected.surveyCode}
                      </strong>
                      {` · ${fmtDateTimeCompact(timelineSelected.startedAt)}`}
                      {` → ${
                        timelineSelected.endedAt
                          ? fmtDateTimeCompact(timelineSelected.endedAt)
                          : 'Đang cập nhật'
                      }`}
                    </>
                  ) : (
                    '—'
                  )}
                </div>
              </div>

              {/* Next arrow (Sau) */}
              <button
                type="button"
                className="btn btn-sm"
                style={{
                  border: '1px solid #d1d5db',
                  background: '#ffffff',
                  color: '#374151',
                  borderRadius: 6,
                  padding: '2px 10px',
                  fontSize: '0.9rem',
                  lineHeight: 1.4,
                }}
                aria-label="Đợt khảo sát sau"
                disabled={
                  selectedIndex >= sortedSurveysAsc.length - 1 ||
                  sortedSurveysAsc.length <= 1
                }
                onClick={() => selectSingleSurvey(selectedIndex + 1)}
              >
                ›
              </button>
            </div>
            {sortedSurveysAsc.length === 1 && (
              <div
                style={{
                  fontSize: '0.8rem',
                  color: '#6b7280',
                  background: '#f3f4f6',
                  border: '1px dashed #d1d5db',
                  borderRadius: 8,
                  padding: '8px 12px',
                }}
              >
                Plot này chỉ có 1 đợt khảo sát — không đủ dữ liệu để điều hướng theo thời gian.
              </div>
            )}
            {sortedSurveysAsc.length === 0 && (
              <div
                style={{
                  fontSize: '0.8rem',
                  color: '#6b7280',
                  background: '#f3f4f6',
                  border: '1px dashed #d1d5db',
                  borderRadius: 8,
                  padding: '8px 12px',
                }}
              >
                Plot này chưa có đợt khảo sát nào.
              </div>
            )}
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
              : 'Chưa có file ảnh web từ Server'}
          </span>
        </div>
      )}

      <div className="map-layout">
        <AgriMapContainer
          plots={visiblePlots}
          focusBounds={selectedSurvey?.orthomosaicBounds || null}
          focusTarget={focusTarget}
          onMapReady={setMapSingle}
        >
          <OrthomosaicLayer
            visible={layers.orthomosaic}
            survey={selectedSurvey}
            plot={selectedPlot}
            opacity={orthomosaicOpacity}
            processingStatus={selectedSurvey?.processingStatus || null}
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

/**
 * SurveyTimelineSlider - discrete, index-based time slider shared by the
 * comparison panels. Same UI/logic as the single-mode slider: the thumb snaps
 * to survey marks (min=0, max=surveys.length-1, step=1), ‹ Trước / › Sau
 * arrows step one survey at a time, and only the selected survey's info line
 * (code · started → ended, right-aligned) is shown below — no tick dots or
 * static labels.
 */
function SurveyTimelineSlider({ surveys, selectedId, onChange, accent = '#15803d' }) {
  const selectedIndex = surveys.findIndex((s) => s.id === selectedId);
  const selected = selectedIndex >= 0 ? surveys[selectedIndex] : null;

  const selectIndex = (index) => {
    if (surveys.length === 0) return;
    const clamped = Math.max(0, Math.min(index, surveys.length - 1));
    const s = surveys[clamped];
    if (!s) return;
    const t = s.startedAt ? new Date(s.startedAt).getTime() : null;
    onChange(s.id, t);
  };

  const compact = (iso) => {
    if (!iso) return '';
    const d = new Date(iso);
    if (Number.isNaN(d.getTime())) return '';
    const time = d.toLocaleTimeString('vi-VN', { hour: '2-digit', minute: '2-digit' });
    const date = d.toLocaleDateString('vi-VN', {
      day: '2-digit',
      month: '2-digit',
      year: 'numeric',
    });
    return `${time} ${date}`;
  };

  return (
    <div style={{ display: 'flex', flexDirection: 'column', gap: 6, marginBottom: 8 }}>
      <span style={{ fontWeight: 600, fontSize: '0.85rem', color: '#374151' }}>
        Thời gian khảo sát
      </span>
      <div style={{ display: 'flex', alignItems: 'center', gap: 8 }}>
        {/* Prev arrow (Trước) */}
        <button
          type="button"
          className="btn btn-sm"
          style={{
            border: '1px solid #d1d5db',
            background: '#ffffff',
            color: '#374151',
            borderRadius: 6,
            padding: '2px 10px',
            fontSize: '0.9rem',
            lineHeight: 1.4,
          }}
          aria-label="Đợt khảo sát trước"
          disabled={selectedIndex <= 0 || surveys.length <= 1}
          onClick={() => selectIndex(selectedIndex - 1)}
        >
          ‹
        </button>

        <div style={{ flex: 1, minWidth: 0 }}>
          <input
            type="range"
            min={0}
            max={Math.max(surveys.length - 1, 0)}
            step={1}
            value={selectedIndex >= 0 ? selectedIndex : 0}
            disabled={surveys.length <= 1}
            style={{ width: '100%', accentColor: accent, cursor: 'pointer' }}
            onChange={(e) => selectIndex(Number(e.target.value))}
          />
          {/* Single info line: only the survey at the current thumb position,
              aligned to the right end of the slider. */}
          <div
            style={{
              marginTop: 2,
              textAlign: 'right',
              fontSize: '0.78rem',
              color: '#374151',
              lineHeight: 1.35,
            }}
          >
            {selected ? (
              <>
                <strong style={{ color: accent }}>{selected.surveyCode}</strong>
                {` · ${compact(selected.startedAt)}`}
                {` → ${
                  selected.endedAt ? compact(selected.endedAt) : 'Đang cập nhật'
                }`}
              </>
            ) : (
              '—'
            )}
          </div>
        </div>

        {/* Next arrow (Sau) */}
        <button
          type="button"
          className="btn btn-sm"
          style={{
            border: '1px solid #d1d5db',
            background: '#ffffff',
            color: '#374151',
            borderRadius: 6,
            padding: '2px 10px',
            fontSize: '0.9rem',
            lineHeight: 1.4,
          }}
          aria-label="Đợt khảo sát sau"
          disabled={selectedIndex >= surveys.length - 1 || surveys.length <= 1}
          onClick={() => selectIndex(selectedIndex + 1)}
        >
          ›
        </button>
      </div>
    </div>
  );
}

