import { useEffect, useState } from 'react';
import { MapContainer, TileLayer, useMap } from 'react-leaflet';
import L from 'leaflet';

const BASE_MAPS = {
  osm: {
    label: 'Bản đồ đường (OSM)',
    url: 'https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png',
    attribution: '&copy; OpenStreetMap contributors',
  },
  satellite: {
    label: 'Vệ tinh (Esri)',
    url: 'https://server.arcgisonline.com/ArcGIS/rest/services/World_Imagery/MapServer/tile/{z}/{y}/{x}',
    attribution: 'Tiles &copy; Esri',
  },
};

function FitBoundsController({ plots }) {
  const map = useMap();

  useEffect(() => {
    if (!plots || plots.length === 0) return;
    const features = plots
      .filter((p) => p.boundary)
      .map((p) => ({
        type: 'Feature',
        geometry: p.boundary,
      }));

    if (features.length === 0) return;

    const layer = L.geoJSON({ type: 'FeatureCollection', features });
    const bounds = layer.getBounds();
    if (bounds.isValid()) {
      map.flyToBounds(bounds, { padding: [40, 40], duration: 0.8 });
    }
  }, [plots, map]);

  return null;
}

export default function AgriMapContainer({
  plots = [],
  center = [10.8512, 106.7704],
  zoom = 16,
  children,
}) {
  const [baseMap, setBaseMap] = useState('satellite');
  const activeLayer = BASE_MAPS[baseMap];

  return (
    <div className="map-wrapper">
      <div className="basemap-switcher">
        {Object.entries(BASE_MAPS).map(([key, cfg]) => (
          <button
            key={key}
            type="button"
            className={`basemap-btn ${baseMap === key ? 'active' : ''}`}
            onClick={() => setBaseMap(key)}
          >
            {cfg.label}
          </button>
        ))}
      </div>

      <MapContainer center={center} zoom={zoom} className="leaflet-host">
        <TileLayer
          key={baseMap}
          url={activeLayer.url}
          attribution={activeLayer.attribution}
          maxZoom={20}
        />
        <FitBoundsController plots={plots} />
        {children}
      </MapContainer>
    </div>
  );
}
