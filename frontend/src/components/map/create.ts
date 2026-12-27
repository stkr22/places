import { AttributionControl, Map as MapLibre } from 'maplibre-gl';
import type { MapOptions } from 'maplibre-gl';

import './setup';

export const NO_MAP = 'This browser can’t draw the map, because WebGL is switched off or missing.';

/** Returns undefined where WebGL is missing. The rest of the app works without a map. */
export function createMap(options: Omit<MapOptions, 'style'>): MapLibre | undefined {
  try {
    const map = new MapLibre({
      style: { version: 8, sources: {}, layers: [] },
      attributionControl: false,
      dragRotate: false,
      pitchWithRotate: false,
      maxPitch: 0,
      ...options,
    });
    // On the left, because the position button sits on the right.
    map.addControl(new AttributionControl({ compact: true }), 'bottom-left');
    map.touchZoomRotate.disableRotation();
    return map;
  } catch (error) {
    console.warn(error);
    return undefined;
  }
}
