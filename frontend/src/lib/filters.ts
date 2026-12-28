// Filters live in the URL, so that a view can be bookmarked and "back" restores it.

import type { Point } from './geolocation';
import { PRICE_LEVELS } from './money';

export const MODES = ['walk', 'bike', 'transit', 'car'] as const;
export type Mode = (typeof MODES)[number];
export const MODE_LABELS: Record<Mode, string> = { walk: 'On foot', bike: 'Bike', transit: 'Transit', car: 'Car' };
export const MAX_MINUTES: Record<Mode, number> = { walk: 120, bike: 120, transit: 60, car: 120 };

/** How "near" is limited: by the time it takes to get there, or by the distance alone. */
export type Reach = Mode | 'radius';
export const RADII_KM = [1, 2, 3, 5, 10, 15, 25, 50, 100, 200] as const;
const DEFAULT_KM = 15;

export interface Filters {
  text: string;
  categories: string[];
  tags: string[];
  minRating?: number;
  liked: boolean;
  prices: number[];
  /** Places without a visit. */
  explore: boolean;
  openNow: boolean;
  /** Also shows places that are closed for good. */
  withClosed: boolean;
  collection?: string;
  /** "me" follows the user's position. */
  near?: 'me' | Point;
  /** What the point was called when it was looked up. */
  nearName?: string;
  /** Only places within the borders of this city, region or country: its entry in OpenStreetMap. */
  area?: string;
  areaName?: string;
  mode: Reach;
  minutes: number;
  km: number;
}

const DEFAULT_MODE: Mode = 'transit';
const DEFAULT_MINUTES = 30;

function parsePoint(value: string | null): Filters['near'] {
  if (value === 'me') return 'me';
  const [lat, lon] = (value ?? '').split(',').map(Number);
  if (!value || lat === undefined || lon === undefined || !(Math.abs(lat) <= 90) || !(Math.abs(lon) <= 180)) return undefined;
  return { lat, lon };
}

export function readFilters(params: URLSearchParams): Filters {
  // Bookmarks from when a region was a kind of "nearby".
  const isOldArea = params.get('mode') === 'area';
  const isDistance = params.get('mode') === 'radius' || isOldArea;
  const mode: Reach = isDistance ? 'radius' : (MODES.find((known) => known === params.get('mode')) ?? DEFAULT_MODE);
  const km = Number(params.get('km'));
  const minutes = Math.round(Number(params.get('min'))) || DEFAULT_MINUTES;
  const rating = Number(params.get('rating'));
  return {
    text: params.get('q') ?? '',
    categories: params.getAll('cat'),
    tags: params.getAll('tag'),
    minRating: rating >= 1 && rating <= 5 ? rating : undefined,
    liked: params.has('liked'),
    prices: PRICE_LEVELS.filter((level) => params.getAll('price').includes(`${level}`)),
    explore: params.has('explore'),
    openNow: params.has('open'),
    withClosed: params.has('closed'),
    collection: params.get('collection') ?? undefined,
    area: params.get('area') || undefined,
    areaName: params.get(isOldArea ? 'at' : 'in') ?? undefined,
    near: isOldArea ? undefined : parsePoint(params.get('near')),
    mode,
    nearName: params.get('at') ?? undefined,
    minutes: isDistance ? DEFAULT_MINUTES : Math.min(Math.max(minutes, 5), MAX_MINUTES[mode as Mode]),
    km: RADII_KM.find((known) => known === km) ?? DEFAULT_KM,
  };
}

export function writeFilters(filters: Filters): URLSearchParams {
  const params = new URLSearchParams();
  if (filters.text) params.set('q', filters.text);
  filters.categories.forEach((category) => params.append('cat', category));
  filters.tags.forEach((tag) => params.append('tag', tag));
  if (filters.minRating) params.set('rating', `${filters.minRating}`);
  if (filters.liked) params.set('liked', '1');
  filters.prices.forEach((level) => params.append('price', `${level}`));
  if (filters.explore) params.set('explore', '1');
  if (filters.openNow) params.set('open', '1');
  if (filters.withClosed) params.set('closed', '1');
  if (filters.collection) params.set('collection', filters.collection);
  if (filters.area) {
    params.set('area', filters.area);
    if (filters.areaName) params.set('in', filters.areaName);
  }
  if (filters.near) {
    params.set('near', filters.near === 'me' ? 'me' : `${filters.near.lat.toFixed(5)},${filters.near.lon.toFixed(5)}`);
    params.set('mode', filters.mode);
    if (filters.mode === 'radius') params.set('km', `${filters.km}`);
    else params.set('min', `${filters.minutes}`);
    if (filters.nearName && filters.near !== 'me') params.set('at', filters.nearName);
  }
  return params;
}

/** Changes with the filters that say where to look, as opposed to what for. */
export function areaKey({ collection, near, mode, minutes, km, area }: Filters): string {
  if (!near && !collection && !area) return '';
  return JSON.stringify([collection, area, near && [near, mode, mode === 'radius' ? km : minutes]]);
}

/** Query string for the API. `origin` is missing while the position is still unknown. */
export function toApiParams(filters: Filters, origin: Point | undefined): string {
  const params = new URLSearchParams();
  if (filters.text.trim()) params.set('text', filters.text.trim());
  filters.categories.forEach((category) => params.append('category', category));
  filters.tags.forEach((tag) => params.append('tags', tag));
  if (filters.minRating) params.set('min_rating', `${filters.minRating}`);
  if (filters.liked) params.set('liked', 'true');
  filters.prices.forEach((level) => params.append('price', `${level}`));
  if (filters.explore) params.set('visited', 'false');
  if (filters.openNow) params.set('open_now', 'true');
  if (filters.withClosed) params.set('include_closed', 'true');
  if (filters.collection) params.set('collection', filters.collection);
  if (filters.area) params.set('area', filters.area);
  if (origin) {
    params.set('lat', origin.lat.toFixed(5));
    params.set('lon', origin.lon.toFixed(5));
    if (filters.mode === 'radius') {
      params.set('radius_m', `${filters.km * 1000}`);
    } else {
      params.set('mode', filters.mode);
      params.set('max_minutes', `${filters.minutes}`);
      params.set('include_outside', 'true');
    }
  }
  return params.toString();
}

/** Says where "near" is, for its chip. */
export function nearLabel({ near, nearName, mode, minutes, km }: Filters): string {
  if (!near) return 'Nearby';
  const limit = mode === 'radius' ? `${km} km` : `${minutes} min, ${MODE_LABELS[mode].toLowerCase()}`;
  if (near === 'me') return limit;
  return nearName ? `${nearName}, ${limit}` : limit;
}

/** Filters that only show in the filter dialog. */
export function hiddenFilterCount(filters: Filters): number {
  return filters.categories.length + filters.tags.length + filters.prices.length + (filters.minRating ? 1 : 0) + (filters.withClosed ? 1 : 0);
}

export function hasFilters(filters: Filters): boolean {
  return writeFilters(filters).size > 0;
}
