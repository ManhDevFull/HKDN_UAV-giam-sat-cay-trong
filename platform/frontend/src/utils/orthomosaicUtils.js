/**
 * Pure GeoJSON coordinate bounding box extractor ([ [minLat, minLon], [maxLat, maxLon] ])
 * compatible with Leaflet LatLngBoundsExpression and Node unit testing.
 */
export function getBoundsFromPlot(plot) {
  const coords = plot?.boundary?.coordinates;
  if (!Array.isArray(coords) || coords.length === 0) return null;

  let minLon = Infinity;
  let minLat = Infinity;
  let maxLon = -Infinity;
  let maxLat = -Infinity;

  const walk = (node) => {
    if (!Array.isArray(node) || node.length === 0) return;
    if (typeof node[0] === 'number' && typeof node[1] === 'number') {
      const [lon, lat] = node;
      if (Number.isFinite(lon) && Number.isFinite(lat)) {
        if (lon < minLon) minLon = lon;
        if (lon > maxLon) maxLon = lon;
        if (lat < minLat) minLat = lat;
        if (lat > maxLat) maxLat = lat;
      }
      return;
    }
    node.forEach(walk);
  };

  walk(coords);
  if (!Number.isFinite(minLat) || !Number.isFinite(minLon)) return null;
  return [
    [minLat, minLon],
    [maxLat, maxLon],
  ];
}

export function resolveApiBaseOrigin(apiBaseUrl = 'http://localhost:8080/api') {
  return String(apiBaseUrl || 'http://localhost:8080/api').replace(/\/api\/?$/, '');
}

export function isBrowserImagePath(rawUrl) {
  if (!rawUrl || typeof rawUrl !== 'string') return false;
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
export function resolveOrthomosaicSource(survey, plot, apiBaseUrl = 'http://localhost:8080/api') {
  const candidates = [
    { url: survey?.orthoPreviewUrl, preview: true },
    { url: survey?.orthomosaicUrl, preview: false },
    { url: survey?.ndviPreviewUrl, preview: false },
  ].filter((c) => Boolean(c.url));

  for (const { url, preview } of candidates) {
    if (url.includes('{z}') && url.includes('{x}') && url.includes('{y}')) {
      return { mode: 'tiles', url, preview };
    }
    if (isBrowserImagePath(url)) {
      const fullUrl = url.startsWith('/') ? `${resolveApiBaseOrigin(apiBaseUrl)}${url}` : url;
      const bounds = survey?.orthomosaicBounds || getBoundsFromPlot(plot);
      if (bounds) {
        return { mode: 'image', url: fullUrl, bounds, preview };
      }
    }
  }

  return null;
}
