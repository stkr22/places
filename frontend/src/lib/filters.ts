// Filters live in the URL, so that a view can be bookmarked and "back" restores it.

import type { Point } from './geolocation';

export const MODES = ['walk', 'bike', 'transit', 'car'] as const;
export type Mode = (typeof MODES)[number];
export const MODE_LABELS: Record<Mode, string> = { walk: 'On foot', bike: 'Bike', transit: 'Transit', car: 'Car' };
export const MAX_MINUTES: Record<Mode, number> = { walk: 120, bike: 120, transit: 60, car: 120 };

export interface Filters {
  text: string;
  categories: string[];
  tags: string[];
  minRating?: number;
  liked: boolean;
  wishlist: boolean;
  openNow: boolean;
  collection?: string;
  /** "me" follows the user's position. */
  near?: 'me' | Point;
  mode: Mode;
  minutes: number;
}

export const DEFAULT_MODE: Mode = 'transit';
export const DEFAULT_MINUTES = 30;

function parsePoint(value: string | null): Filters['near'] {
  if (value === 'me') return 'me';
  const [lat, lon] = (value ?? '').split(',').map(Number);
  if (!value || lat === undefined || lon === undefined || !(Math.abs(lat) <= 90) || !(Math.abs(lon) <= 180)) return undefined;
  return { lat, lon };
}

export function readFilters(params: URLSearchParams): Filters {
  const mode = MODES.find((known) => known === params.get('mode')) ?? DEFAULT_MODE;
  const minutes = Math.round(Number(params.get('min'))) || DEFAULT_MINUTES;
  const rating = Number(params.get('rating'));
  return {
    text: params.get('q') ?? '',
    categories: params.getAll('cat'),
    tags: params.getAll('tag'),
    minRating: rating >= 1 && rating <= 5 ? rating : undefined,
    liked: params.has('liked'),
    wishlist: params.has('wishlist'),
    openNow: params.has('open'),
    collection: params.get('collection') ?? undefined,
    near: parsePoint(params.get('near')),
    mode,
    minutes: Math.min(Math.max(minutes, 5), MAX_MINUTES[mode]),
  };
}

export function writeFilters(filters: Filters): URLSearchParams {
  const params = new URLSearchParams();
  if (filters.text) params.set('q', filters.text);
  filters.categories.forEach((category) => params.append('cat', category));
  filters.tags.forEach((tag) => params.append('tag', tag));
  if (filters.minRating) params.set('rating', `${filters.minRating}`);
  if (filters.liked) params.set('liked', '1');
  if (filters.wishlist) params.set('wishlist', '1');
  if (filters.openNow) params.set('open', '1');
  if (filters.collection) params.set('collection', filters.collection);
  if (filters.near) {
    params.set('near', filters.near === 'me' ? 'me' : `${filters.near.lat.toFixed(5)},${filters.near.lon.toFixed(5)}`);
    params.set('mode', filters.mode);
    params.set('min', `${filters.minutes}`);
  }
  return params;
}

/** Changes with the filters that say where to look, as opposed to what for. */
export function areaKey({ collection, near, mode, minutes }: Filters): string {
  return JSON.stringify(near ? [collection, near, mode, minutes] : collection ? [collection] : '').replace(/^""$/, '');
}

/** Query string for the API. `origin` is missing while the position is still unknown. */
export function toApiParams(filters: Filters, origin: Point | undefined): string {
  const params = new URLSearchParams();
  if (filters.text.trim()) params.set('text', filters.text.trim());
  filters.categories.forEach((category) => params.append('category', category));
  filters.tags.forEach((tag) => params.append('tags', tag));
  if (filters.minRating) params.set('min_rating', `${filters.minRating}`);
  if (filters.liked) params.set('liked', 'true');
  if (filters.wishlist) params.set('visited', 'false');
  if (filters.openNow) params.set('open_now', 'true');
  if (filters.collection) params.set('collection', filters.collection);
  if (origin) {
    params.set('lat', origin.lat.toFixed(5));
    params.set('lon', origin.lon.toFixed(5));
    params.set('mode', filters.mode);
    params.set('max_minutes', `${filters.minutes}`);
    params.set('include_outside', 'true');
  }
  return params.toString();
}

/** Filters that only show in the filter dialog. */
export function hiddenFilterCount(filters: Filters): number {
  return filters.categories.length + filters.tags.length + (filters.minRating ? 1 : 0);
}

export function hasFilters(filters: Filters): boolean {
  return writeFilters(filters).size > 0;
}
