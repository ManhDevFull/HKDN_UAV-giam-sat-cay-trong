import { useEffect, useRef } from 'react';
import { GeoJSON } from 'react-leaflet';
import alertsDemoGeoJson from '../../mock/alerts.mock.geojson';

const PLOT_STYLE = {
  color: '#16a34a',
  weight: 2.5,
  fillColor: '#22c55e',
  fillOpacity: 0.12,
};

function getAlertStyle(feature, focusedAlertCode) {
  const props = feature?.properties || {};
  const code = props.alert_code || props.alertCode;
  const isFocused = Boolean(focusedAlertCode && code === focusedAlertCode);
  const severity = (props.severity || '').toLowerCase();
  const fillColor = severity === 'high' ? '#dc2626' : severity === 'medium' ? '#f59e0b' : '#3b82f6';
  return {
    color: isFocused ? '#ffffff' : fillColor,
    weight: isFocused ? 4 : 2,
    fillColor,
    fillOpacity: isFocused ? 0.65 : 0.4,
  };
}

function formatNumber(val) {
  return typeof val === 'number' && Number.isFinite(val) ? Number(val.toFixed(4)) : (val ?? '—');
}

// Tính trung tâm (Vĩ độ, Kinh độ) từ hình dạng GeoJSON alerts (tọa độ GeoJSON là [Kinh độ, Vĩ độ]).
function getGeometryCenterLatLon(geometry) {
  if (!geometry || !geometry.coordinates) return null;
  const { type, coordinates } = geometry;
  if (type === 'Point') {
    const [lon, lat] = coordinates;
    return [lat, lon];
  }
  if (type === 'Polygon') {
    const ring = coordinates[0];
    if (!ring || ring.length === 0) return null;
    let sumLat = 0, sumLon = 0, n = 0;
    for (const [lon, lat] of ring) {
      sumLon += lon;
      sumLat += lat;
      n++;
    }
    return [sumLat / n, sumLon / n];
  }
  if (type === 'MultiPolygon') {
    for (const poly of coordinates) {
      const ring = poly[0];
      if (!ring || ring.length === 0) continue;
      let sumLat = 0, sumLon = 0, n = 0;
      for (const [lon, lat] of ring) {
        sumLon += lon;
        sumLat += lat;
        n++;
      }
      if (n > 0) return [sumLat / n, sumLon / n];
    }
    return null;
  }
  return null;
}

export default function VectorFeatureLayer({
  plots = [],
  alertsGeoJson = null,
  isSyntheticDemo = false,
  surveyId = 'demo',
  focusedAlertCode = null,
  focusTick = 0,
  showPlots = true,
  showAlerts = true,
}) {
  const alertLayerRefs = useRef({});

  useEffect(() => {
    if (!focusedAlertCode) return;
    const targetLayer = alertLayerRefs.current[focusedAlertCode];
    if (targetLayer && typeof targetLayer.openPopup === 'function') {
      const timer = setTimeout(() => {
        targetLayer.openPopup();
      }, 250);
      return () => clearTimeout(timer);
    }
    return undefined;
  }, [focusedAlertCode, focusTick, alertsGeoJson, showAlerts]);
  const plotFeatureCollection = {
    type: 'FeatureCollection',
    features: plots
      .filter((p) => p.boundary)
      .map((p) => ({
        type: 'Feature',
        properties: {
          id: p.id,
          name: p.name,
          cropType: p.cropType,
          ownerName: p.ownerName,
          areaM2: p.areaM2,
          demoLabel: p.demoLabel,
        },
        geometry: p.boundary,
      })),
  };

  const activeAlertsData = alertsGeoJson || alertsDemoGeoJson;
  const showDemoTag = !alertsGeoJson || isSyntheticDemo;

  const onEachPlot = (feature, layer) => {
    const { name, cropType, ownerName, areaM2, demoLabel } = feature.properties;
    const formattedArea = areaM2 ? `${Number(areaM2).toLocaleString('vi-VN')} m²` : 'Chưa xác định';
    layer.bindPopup(
      `<div style="min-width:180px">
        <strong>${name}</strong>${demoLabel ? ' <span style="color:#b45309">[DEMO]</span>' : ''}<br/>
        <span>Cây trồng: <b>${cropType}</b></span><br/>
        <span>Chủ hộ/HTX: ${ownerName || '—'}</span><br/>
        <span>Diện tích: ${formattedArea}</span>
      </div>`
    );
  };

  const onEachAlert = (feature, layer) => {
    const props = feature.properties || {};
    const alertCode = props.alert_code || props.alertCode || 'ALERT';
    const unitCode = props.unit_code || props.unitCode || '—';
    const indexName = props.index_name || props.indexName || 'NDVI';
    const observedValue = formatNumber(props.observed_value ?? props.observedValue);
    const referenceValue = formatNumber(props.reference_value ?? props.referenceValue);
    const severity = props.severity || '—';
    const priorityScore = props.priority_score != null ? ` · Ưu tiên: <b>${Number(props.priority_score).toFixed(1)}</b>` : '';
    const reason = props.reason || '';

    const center = getGeometryCenterLatLon(feature.geometry);
    const posHtml = center
      ? `<span style="color:#6b7280">Kinh độ ${center[1].toFixed(5)}, Vĩ độ ${center[0].toFixed(5)}</span>`
      : '<span style="color:#9ca3af">Chưa xác định vị trí</span>';

    alertLayerRefs.current[alertCode] = layer;

    layer.bindPopup(
      `<div style="min-width:210px">
        <strong>${alertCode}</strong>${showDemoTag ? ' <span style="color:#b45309">[DEMO]</span>' : ''}<br/>
        <span>Ô lưới: <b>${unitCode}</b></span><br/>
        <span>Vùng cần kiểm tra thực địa (sàng lọc)</span><br/>
        <span>${posHtml}</span><br/>
        <span>Chỉ số: <b>${indexName}</b> (${observedValue} / ref ${referenceValue})</span><br/>
        <span>Mức độ: <b>${severity}</b>${priorityScore}</span><br/>
        <span>${reason}</span>
      </div>`
    );
  };

  return (
    <>
      {showPlots && plotFeatureCollection.features.length > 0 && (
        <GeoJSON
          key={`plots-${plots.map((p) => p.id).join('-')}`}
          data={plotFeatureCollection}
          style={PLOT_STYLE}
          onEachFeature={onEachPlot}
        />
      )}

      {showAlerts && activeAlertsData?.features?.length > 0 && (
        <GeoJSON
          key={`alerts-${alertsGeoJson ? `live-${surveyId}-${activeAlertsData.features.length}` : 'demo'}-${focusedAlertCode || 'none'}`}
          data={activeAlertsData}
          style={(feature) => getAlertStyle(feature, focusedAlertCode)}
          onEachFeature={onEachAlert}
        />
      )}
    </>
  );
}
