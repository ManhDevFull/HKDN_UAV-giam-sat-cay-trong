import { GeoJSON } from 'react-leaflet';
import alertsDemoGeoJson from '../../mock/alerts.mock.geojson';

const PLOT_STYLE = {
  color: '#16a34a',
  weight: 2.5,
  fillColor: '#22c55e',
  fillOpacity: 0.12,
};

function getAlertStyle(feature) {
  const severity = feature?.properties?.severity;
  const color = severity === 'high' ? '#dc2626' : severity === 'medium' ? '#f59e0b' : '#3b82f6';
  return {
    color,
    weight: 2,
    fillColor: color,
    fillOpacity: 0.4,
  };
}

export default function VectorFeatureLayer({
  plots = [],
  showPlots = true,
  showAlerts = true,
}) {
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
    const { alertCode, indexName, observedValue, referenceValue, severity, reason } = feature.properties;
    layer.bindPopup(
      `<div style="min-width:190px">
        <strong>${alertCode}</strong> <span style="color:#b45309">[DEMO]</span><br/>
        <span>Chỉ số: <b>${indexName}</b> (${observedValue} / ref ${referenceValue})</span><br/>
        <span>Mức độ: <b>${severity}</b></span><br/>
        <span>${reason || ''}</span>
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

      {showAlerts && (
        <GeoJSON
          key="alerts-demo"
          data={alertsDemoGeoJson}
          style={getAlertStyle}
          onEachFeature={onEachAlert}
        />
      )}
    </>
  );
}
