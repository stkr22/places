// The user's own position, shared by the map, "nearby" and the place form.
// Watching starts on request, because that is when the browser asks for permission.

import { useSyncExternalStore } from 'react';

export interface Point {
  lat: number;
  lon: number;
}

export interface Geolocation {
  status: 'off' | 'waiting' | 'on' | 'denied' | 'unavailable';
  position?: Point & { accuracy: number };
  /** Follows the position in coarse steps, so that a search doesn't rerun with every metre walked. */
  anchor?: Point;
}

const ANCHOR_STEP_M = 150;

let state: Geolocation = { status: 'off' };
let watch: number | undefined;
const listeners = new Set<() => void>();

function set(next: Geolocation): void {
  state = next;
  listeners.forEach((listener) => listener());
}

export function distanceM(a: Point, b: Point): number {
  const rad = Math.PI / 180;
  const h =
    Math.sin(((b.lat - a.lat) * rad) / 2) ** 2 +
    Math.cos(a.lat * rad) * Math.cos(b.lat * rad) * Math.sin(((b.lon - a.lon) * rad) / 2) ** 2;
  return 2 * 6_371_009 * Math.asin(Math.sqrt(h));
}

export function startGeolocation(): void {
  if (watch !== undefined) return;
  if (!('geolocation' in navigator)) {
    set({ status: 'unavailable' });
    return;
  }
  if (!state.position) set({ status: 'waiting' });
  watch = navigator.geolocation.watchPosition(
    ({ coords }) => {
      const position = { lat: coords.latitude, lon: coords.longitude, accuracy: coords.accuracy };
      const moved = !state.anchor || distanceM(state.anchor, position) > ANCHOR_STEP_M;
      set({ status: 'on', position, anchor: moved ? { lat: position.lat, lon: position.lon } : state.anchor });
    },
    (error) => {
      // Losing the signal for a moment is no reason to forget where the user was.
      if (state.position && error.code !== error.PERMISSION_DENIED) return;
      if (watch !== undefined) navigator.geolocation.clearWatch(watch);
      watch = undefined;
      set({ status: error.code === error.PERMISSION_DENIED ? 'denied' : 'unavailable' });
    },
    { enableHighAccuracy: true, maximumAge: 10_000, timeout: 20_000 },
  );
}

export function useGeolocation(): Geolocation {
  return useSyncExternalStore(
    (listener) => {
      listeners.add(listener);
      return () => listeners.delete(listener);
    },
    () => state,
  );
}

export const GEOLOCATION_HELP: Partial<Record<Geolocation['status'], string>> = {
  denied: 'Your browser blocks access to your position. Allow it in the site settings, or pick a point on the map.',
  unavailable: "Your position can't be determined right now. Pick a point on the map instead.",
};
