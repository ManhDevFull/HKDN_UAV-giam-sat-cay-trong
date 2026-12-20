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

function FitBoundsController({ plots, focusBounds, focusTarget }) {
  const map = useMap();

  useEffect(() => {
    if (!focusTarget) return;
    if (Array.isArray(focusTarget.bounds) && focusTarget.bounds.length === 2) {
      const targetBounds = L.latLngBounds(focusTarget.bounds);
      if (targetBounds.isValid()) {
        map.flyToBounds(targetBounds, { padding: [70, 70], maxZoom: 21, duration: 0.7 });
        return;
      }
    }
    if (Array.isArray(focusTarget.center) && focusTarget.center.length === 2) {
      map.flyTo(focusTarget.center, 20, { duration: 0.7 });
    }
  }, [focusTarget, map]);

  useEffect(() => {
    if (focusTarget) return;
    if (Array.isArray(focusBounds) && focusBounds.length === 2) {
      const rasterBounds = L.latLngBounds(focusBounds);
      if (rasterBounds.isValid()) {
        map.flyToBounds(rasterBounds, { padding: [40, 40], maxZoom: 21, duration: 0.8 });
        return;
      }
    }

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
  }, [plots, focusBounds, focusTarget, map]);

  return null;
}

export default function AgriMapContainer({
  plots = [],
  focusBounds = null,
  focusTarget = null,
  center = [10.8512, 106.7704],
  zoom = 16,
  children,
  onMapReady,
}) {
  const [baseMap, setBaseMap] = useState('satellite');
  const activeLayer = BASE_MAPS[baseMap];

  // Emit the Leaflet map instance to the parent once it's ready so the parent
  // can wire up cross-map sync (pan/zoom) in compare mode.
  function MapReadyEmitter() {
    const map = useMap();
    useEffect(() => {
      if (onMapReady) onMapReady(map);
    }, [map, onMapReady]);
    return null;
  }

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

      <MapContainer center={center} zoom={zoom} maxZoom={22} className="leaflet-host">
        <TileLayer
          key={baseMap}
          url={activeLayer.url}
          attribution={activeLayer.attribution}
          maxNativeZoom={19}
          maxZoom={22}
        />
        <FitBoundsController plots={plots} focusBounds={focusBounds} focusTarget={focusTarget} />
        <MapReadyEmitter />
        {children}
      </MapContainer>
    </div>
  );
}
