import { useEffect, useMemo, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import AgriMapContainer from '../../components/map/AgriMapContainer';
import VectorFeatureLayer from '../../components/map/VectorFeatureLayer';
import OrthomosaicLayer, { resolveOrthomosaicSource } from '../../components/map/OrthomosaicLayer';
import MapLayerControl from '../../components/map/MapLayerControl';
import { plotService } from '../../services/plotService';
import { surveyService } from '../../services/surveyService';

export default function MapPage() {
  const [searchParams] = useSearchParams();
  const initialPlotId = searchParams.get('plotId') || '';
  const initialSurveyId = searchParams.get('surveyId') || '';

  const [plots, setPlots] = useState([]);
  const [selectedPlotId, setSelectedPlotId] = useState(initialPlotId);
  const [surveys, setSurveys] = useState([]);
  const [selectedSurveyId, setSelectedSurveyId] = useState(initialSurveyId);
  const [surveyResults, setSurveyResults] = useState(null);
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
    if (!selectedSurveyId || selectedSurveyId.startsWith('demo-')) {
      setSurveyResults(null);
      return;
    }
    surveyService.getResults(selectedSurveyId).then((res) => {
      setSurveyResults(res);
    });
  }, [selectedSurveyId]);

  const selectedPlot = useMemo(
    () => plots.find((p) => p.id === selectedPlotId) || null,
    [plots, selectedPlotId]
  );

  const selectedSurvey = useMemo(() => {
    const base = surveys.find((s) => s.id === selectedSurveyId) || null;
    if (!base) return null;
    return surveyResults ? { ...base, ...surveyResults } : base;
  }, [surveys, selectedSurveyId, surveyResults]);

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
            <strong>Survey:</strong> {selectedSurvey.surveyCode}
          </span>
          <span>
            <strong>Phương thức:</strong> {selectedSurvey.acquisitionMethod || '—'}
          </span>
          <span>
            <strong>Trạng thái xử lý:</strong> {selectedSurvey.processingStatus}
          </span>
          <span>
            <strong>Orthomosaic:</strong>{' '}
            {orthomosaicSource && !orthomosaicSource.isDemo
              ? 'Đang hiển thị từ Server (LIVE)'
              : 'Chưa có file từ Server — đang hiển thị lớp DEMO'}
          </span>
        </div>
      )}

      <div className="map-layout">
        <AgriMapContainer plots={visiblePlots}>
          <OrthomosaicLayer
            visible={layers.orthomosaic}
            survey={selectedSurvey}
            plot={selectedPlot}
            opacity={orthomosaicOpacity}
          />
          <VectorFeatureLayer
            plots={visiblePlots}
            showPlots={layers.plots}
            showAlerts={layers.alerts}
          />
        </AgriMapContainer>

        <MapLayerControl
          layers={layers}
          onToggle={handleToggleLayer}
          orthomosaicOpacity={orthomosaicOpacity}
          onOpacityChange={setOrthomosaicOpacity}
          orthomosaicStatus={orthomosaicSource && !orthomosaicSource.isDemo ? 'LIVE' : 'DEMO'}
        />
      </div>
    </div>
  );
}
