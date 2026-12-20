import { useEffect, useRef } from 'react';

/**
 * useMapSync - Bidirectional pan/zoom sync between two Leaflet map instances.
 *
 * Uses `source.getCenter()` and `source.getZoom()` and locks syncing until
 * the driven map finishes settling (with `animate: false` to avoid async bounce loops).
 */
export default function useMapSync(mapA, mapB) {
  const syncing = useRef(false);
  const raf = useRef(null);

  const drive = useRef((source, target) => {
    if (!target || syncing.current) return;
    const center = source.getCenter();
    const zoom = source.getZoom();
    if (!center || !Number.isFinite(zoom)) return;

    if (raf.current) cancelAnimationFrame(raf.current);
    raf.current = requestAnimationFrame(() => {
      syncing.current = true;
      try {
        target.setView(center, zoom, { animate: false });
      } finally {
        setTimeout(() => {
          syncing.current = false;
        }, 60);
      }
    });
  });

  useEffect(() => {
    if (!mapA || !mapB) return () => {};

    const onAMove = () => drive.current(mapA, mapB);
    const onBMove = () => drive.current(mapB, mapA);

    mapA.on('moveend zoomend', onAMove);
    mapB.on('moveend zoomend', onBMove);

    return () => {
      if (raf.current) cancelAnimationFrame(raf.current);
      mapA.off('moveend zoomend', onAMove);
      mapB.off('moveend zoomend', onBMove);
      syncing.current = false;
    };
  }, [mapA, mapB]);

  return null;
}
