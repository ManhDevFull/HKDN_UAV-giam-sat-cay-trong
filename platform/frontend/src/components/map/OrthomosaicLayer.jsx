import { useMemo } from 'react';
import { ImageOverlay, TileLayer } from 'react-leaflet';
import { resolveOrthomosaicSource as resolveSource } from '../../utils/orthomosaicUtils';

export function resolveOrthomosaicSource(survey, plot) {
  const apiBase = import.meta.env.VITE_API_BASE_URL || 'http://localhost:8080/api';
  return resolveSource(survey, plot, apiBase);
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
