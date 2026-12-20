import { useEffect, useRef } from 'react';

/**
 * useMapSync - Bidirectional pan/zoom sync between two Leaflet map instances.
 *
 * When map A moves (pan or zoom), map B flies to the same center/zoom, and vice
 * versa. A lock flag (`syncing`) prevents feedback loops: while one map is being
 * driven programmatically by the other, its own moveend/zoomend handlers are
 * ignored.
 *
 * Usage:
 *   const [mapA, setMapA] = useState(null);
 *   const [mapB, setMapB] = useState(null);
 *   useMapSync(mapA, mapB);
 *
 * Pan/zoom on either map drives the other. Debounced via requestAnimationFrame
 * so rapid drags don't spam flyTo calls.
 */
export default function useMapSync(mapA, mapB) {
  const syncing = useRef(false);
  const raf = useRef(null);

  const drive = useRef((source, target) => {
    if (!target || syncing.current) return;
    const { center, zoom } = source;
    syncing.current = true;
    if (raf.current) cancelAnimationFrame(raf.current);
    raf.current = requestAnimationFrame(() => {
      target.setZoom(Math.round(zoom), { animate: false, duration: 0 });
      target.panTo(center, { animate: true, duration: 0.4 });
      syncing.current = false;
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
