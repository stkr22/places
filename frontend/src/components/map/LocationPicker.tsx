// Fine-tunes the location of a place: the map moves under a pin that stays in
// the centre. Easier with a thumb than dragging a small pin.

import { useEffect, useEffectEvent, useRef, useState } from 'react';
import { NavigationControl } from 'maplibre-gl';
import type { Map as MapLibre } from 'maplibre-gl';

import type { CategoryRef } from '../../api/types';
import type { Point } from '../../lib/geolocation';
import { useIsDark } from '../../lib/useMediaQuery';
import { CategoryPlate } from '../ui/Plate';
import { createMap, NO_MAP } from './create';
import { loadStyle } from './style';

interface Props {
  value: Point;
  /** How close to start; a value that is only a rough guess needs an overview. */
  zoom?: number;
  category?: CategoryRef;
  onChange: (point: Point) => void;
}

export function LocationPicker({ value, zoom = 16, category, onChange }: Props) {
  const container = useRef<HTMLDivElement>(null);
  const mapRef = useRef<MapLibre>(null);
  const [broken, setBroken] = useState(false);
  const dark = useIsDark();
  const initial = useEffectEvent(() => ({ ...value, zoom }));
  const change = useEffectEvent((point: Point) => onChange(point));

  useEffect(() => {
    if (!container.current) return;
    const { lat, lon, zoom } = initial();
    // Scrolling the form must not zoom the map.
    const map = createMap({ container: container.current, center: [lon, lat], zoom, scrollZoom: false });
    if (!map) {
      setBroken(true);
      return;
    }
    mapRef.current = map;
    // Fingers pinch; without the wheel, a mouse has no other way.
    if (window.matchMedia('(pointer: fine)').matches) map.addControl(new NavigationControl({ showCompass: false }), 'top-right');
    map.on('moveend', (event) => {
      // Only moves by the user count; those from outside come with the new value already.
      if (!event.originalEvent) return;
      const center = map.getCenter().wrap();
      change({ lat: center.lat, lon: center.lng });
    });
    map.once('idle', () => {
      container.current?.querySelector('.maplibregl-ctrl-attrib')?.classList.remove('maplibregl-compact-show');
    });
    return () => {
      mapRef.current = null;
      map.remove();
    };
  }, []);

  useEffect(() => {
    let current = true;
    void loadStyle(dark).then((style) => {
      if (current) mapRef.current?.setStyle(style, { diff: false });
    });
    return () => {
      current = false;
    };
  }, [dark]);

  useEffect(() => {
    const map = mapRef.current;
    if (!map) return;
    const center = map.getCenter();
    if (Math.abs(center.lat - value.lat) + Math.abs(center.lng - value.lon) > 1e-6) {
      map.jumpTo({ center: [value.lon, value.lat], zoom: Math.max(map.getZoom(), 15) });
    }
  }, [value.lat, value.lon]);

  if (broken) return <p className="text-muted">{NO_MAP}</p>;
  return (
    <div className="relative h-56 overflow-hidden rounded-xl border border-line">
      <div ref={container} role="region" aria-label="Location of the place. Move the map to correct it." className="h-full w-full" />
      <div className="pointer-events-none absolute left-1/2 top-1/2 flex -translate-x-1/2 -translate-y-full flex-col items-center">
        <CategoryPlate category={category} size="md" />
        <span className="h-2.5 w-0.5 bg-ink" />
      </div>
    </div>
  );
}
