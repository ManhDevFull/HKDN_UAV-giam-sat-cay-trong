import { useMemo } from 'react';
import { ImageOverlay, TileLayer } from 'react-leaflet';
import L from 'leaflet';

function getBoundsFromPlot(plot) {
  if (!plot?.boundary) return null;
  try {
    const bounds = L.geoJSON({ type: 'Feature', geometry: plot.boundary }).getBounds();
    return bounds.isValid() ? bounds : null;
  } catch {
    return null;
  }
}

function resolveApiBaseOrigin() {
  const apiBase = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8080/api';
  return apiBase.replace(/\/api\/?$/, '');
}

function isBrowserImagePath(rawUrl) {
  const clean = rawUrl.split('?')[0].toLowerCase();
  if (clean.endsWith('.tif') || clean.endsWith('.tiff')) {
    return false;
  }
  return (
    rawUrl.startsWith('http://') ||
    rawUrl.startsWith('https://') ||
    rawUrl.startsWith('/api/') ||
    rawUrl.startsWith('/storage/')
  );
}

/**
 * Resolves how the real orthomosaic should be rendered:
 * 1. XYZ TileLayer if URL contains {z}/{x}/{y}
 * 2. ImageOverlay if a browser-renderable HTTP/API image URL is available
 *    Priority: orthoPreviewUrl > orthomosaicUrl > ndviPreviewUrl
 * 3. null when no real orthomosaic/preview file is available from the server
 */
export function resolveOrthomosaicSource(survey, plot) {
  const candidates = [
    { url: survey?.orthoPreviewUrl, preview: true },
    { url: survey?.orthomosaicUrl, preview: false },
    { url: survey?.ndviPreviewUrl, preview: false },
  ].filter((c) => c.url);

  for (const { url, preview } of candidates) {
    if (url.includes('{z}') && url.includes('{x}') && url.includes('{y}')) {
      return { mode: 'tiles', url, isDemo: false, preview };
    }
    if (isBrowserImagePath(url)) {
      const fullUrl = url.startsWith('/') ? `${resolveApiBaseOrigin()}${url}` : url;
      const bounds = survey?.orthomosaicBounds || getBoundsFromPlot(plot);
      if (bounds) {
        return { mode: 'image', url: fullUrl, bounds, isDemo: false, preview };
      }
    }
  }

  return null;
}

export default function OrthomosaicLayer({
  visible = true,
  survey = null,
  plot = null,
  opacity = 0.85,
  processingStatus = null,
}) {
  const source = useMemo(() => resolveOrthomosaicSource(survey, plot), [survey, plot]);

  // NDVI/orthomosaic layer is only rendered once the survey processing is done.
  if (processingStatus && processingStatus !== 'COMPLETED') return null;

  if (!visible || !source) return null;

  if (source.mode === 'tiles') {
    return (
      <TileLayer
        key={`ortho-tiles-${survey?.id || 'default'}`}
        url={source.url}
        opacity={opacity}
        maxZoom={22}
        zIndex={300}
      />
    );
  }

  if (!source.url || !source.bounds) return null;

  return (
    <ImageOverlay
      key={`ortho-img-${survey?.id || 'none'}-${plot?.id || 'none'}`}
      url={source.url}
      bounds={source.bounds}
      opacity={opacity}
      zIndex={300}
    />
  );
}
