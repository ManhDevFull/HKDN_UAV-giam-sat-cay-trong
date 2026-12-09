import apiClient from './apiClient';
import alertsDemoGeoJson from '../mock/alerts.mock.geojson';

function computeBoundsAndCenter(geometry) {
  if (!geometry?.coordinates) return { center: null, bounds: null };
  const coords = [];
  const collect = (arr) => {
    if (!Array.isArray(arr) || arr.length === 0) return;
    if (typeof arr[0] === 'number' && typeof arr[1] === 'number') {
      coords.push(arr);
    } else {
      arr.forEach(collect);
    }
  };
  collect(geometry.coordinates);
  if (coords.length === 0) return { center: null, bounds: null };

  let minLon = Infinity;
  let minLat = Infinity;
  let maxLon = -Infinity;
  let maxLat = -Infinity;
  for (const [lon, lat] of coords) {
    if (lon < minLon) minLon = lon;
    if (lon > maxLon) maxLon = lon;
    if (lat < minLat) minLat = lat;
    if (lat > maxLat) maxLat = lat;
  }
  return {
    center: [(minLat + maxLat) / 2, (minLon + maxLon) / 2],
    bounds: [
      [minLat, minLon],
      [maxLat, maxLon],
    ],
  };
}

function mapMockAlerts() {
  return (alertsDemoGeoJson.features || []).map((f, idx) => {
    const props = f.properties || {};
    const { center, bounds } = computeBoundsAndCenter(f.geometry);
    return {
      id: props.id || `demo-alert-${idx + 1}`,
      surveyId: props.surveyId || 'demo-survey-1',
      surveyCode: props.surveyCode || 'SRV-DEMO-01',
      plotId: props.plotId || 'demo-plot-1',
      plotName: props.plotName || 'Vườn Chuối A1 (DEMO)',
      unitId: props.unitId || `demo-unit-${idx + 1}`,
      unitCode: props.unitCode || props.unit_id || `demo:1:${idx + 1}`,
      alertCode: props.alertCode || props.alert_code || `ALT-DEMO-${idx + 1}`,
      anomalyType: props.anomalyType || props.anomaly_type || 'absolute',
      indexName: props.indexName || props.index_name || 'NDVI',
      observedValue: props.observedValue ?? props.observed_value ?? 0,
      referenceValue: props.referenceValue ?? props.reference_value ?? null,
      severity: props.severity || 'medium',
      priorityScore: props.priorityScore ?? props.priority_score ?? 50,
      geometry: f.geometry,
      center,
      bounds,
      status: props.status || 'PENDING',
      reason: props.reason || '',
      createdAt: null,
      demoLabel: true,
    };
  });
}

export const alertService = {
  async list({ surveyId = '', plotId = '', status = '', severity = '', page = 0, size = 50 } = {}) {
    try {
      const response = await apiClient.get('/alerts', {
        params: {
          surveyId: surveyId || undefined,
          plotId: plotId || undefined,
          status: status || undefined,
          severity: severity || undefined,
          page,
          size,
        },
      });
      return {
        items: response.data?.content || [],
        total: response.data?.totalElements || 0,
        isDemo: false,
      };
    } catch {
      const filtered = mapMockAlerts().filter((a) => {
        if (surveyId && a.surveyId !== surveyId) return false;
        if (plotId && a.plotId !== plotId) return false;
        if (status && a.status !== status) return false;
        if (severity && a.severity !== severity) return false;
        return true;
      });
      return {
        items: filtered,
        total: filtered.length,
        isDemo: true,
      };
    }
  },

  async updateStatus(alertId, status) {
    const response = await apiClient.patch(`/alerts/${alertId}/status`, { status });
    return response.data;
  },
};
