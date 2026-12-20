import { useMemo } from 'react';
import { ImageOverlay, TileLayer } from 'react-leaflet';
import L from 'leaflet';

/**
 * Generates a lightweight synthetic aerial-field canvas image for DEMO mode
 * when no real Orthomosaic URL/tiles are available from the backend yet.
 */
function createDemoOrthomosaicDataUrl() {
  const canvas = document.createElement('canvas');
  canvas.width = 256;
  canvas.height = 256;
  const ctx = canvas.getContext('2d');
  if (!ctx) return '';

  // Base vegetation gradient
  const grad = ctx.createLinearGradient(0, 0, 256, 256);
  grad.addColorStop(0, '#2d6a4f');
  grad.addColorStop(0.5, '#40916c');
  grad.addColorStop(1, '#52b788');
  ctx.fillStyle = grad;
  ctx.fillRect(0, 0, 256, 256);

  // Crop row stripes
  ctx.strokeStyle = 'rgba(27, 67, 50, 0.35)';
  ctx.lineWidth = 3;
  for (let y = 8; y < 256; y += 12) {
    ctx.beginPath();
    ctx.moveTo(0, y);
    ctx.lineTo(256, y);
    ctx.stroke();
  }

  // Subtle stressed patch to illustrate visual inspection
  const patch = ctx.createRadialGradient(185, 75, 6, 185, 75, 42);
  patch.addColorStop(0, 'rgba(217, 119, 6, 0.72)');
  patch.addColorStop(1, 'rgba(217, 119, 6, 0)');
  ctx.fillStyle = patch;
  ctx.fillRect(135, 25, 100, 100);

  // Watermark DEMO
  ctx.fillStyle = 'rgba(255, 255, 255, 0.75)';
  ctx.font = 'bold 14px sans-serif';
  ctx.fillText('ORTHOMOSAIC DEMO', 12, 240);

  return canvas.toDataURL('image/png');
}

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
 * Resolves how the orthomosaic should be rendered:
 * 1. XYZ TileLayer if URL contains {z}/{x}/{y}
 * 2. ImageOverlay if a browser-renderable HTTP/API image URL is available
 *    Priority: orthoPreviewUrl > orthomosaicUrl > ndviPreviewUrl
 * 3. Fallback DEMO ImageOverlay fitted to the selected plot boundary (if bounds known)
 * 4. null when nothing can be rendered at all (no source, no bounds)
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
        return { mode: 'image', url: fullUrl, bounds, isDemo: Boolean(survey?.demoLabel), preview };
      }
    }
  }

  const fallbackBounds = getBoundsFromPlot(plot);
  if (fallbackBounds) {
    return {
      mode: 'demo',
      url: null,
      bounds: fallbackBounds,
      isDemo: true,
      preview: false,
    };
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
  const demoImageUrl = useMemo(() => createDemoOrthomosaicDataUrl(), []);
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

  const imageUrl = source.mode === 'demo' ? demoImageUrl : source.url;
  if (!imageUrl || !source.bounds) return null;

  return (
    <ImageOverlay
      key={`ortho-img-${survey?.id || 'demo'}-${plot?.id || 'none'}`}
      url={imageUrl}
      bounds={source.bounds}
      opacity={opacity}
      zIndex={300}
    />
  );
}
