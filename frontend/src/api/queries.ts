// Every query key and query definition lives here, so invalidation can name
// exactly the data a mutation changed instead of sweeping broad prefixes.

import { keepPreviousData, queryOptions } from '@tanstack/react-query';

import { api } from './client';
import type {
  AreaListing,
  AreaRead,
  AuthSessionRead,
  Candidate,
  CategoryRead,
  CollectionRead,
  CollectionSummary,
  MeRead,
  PlaceRead,
  SearchResponse,
  SimilarPlace,
  TagRead,
  UnclearMatch,
} from './types';

export const meQuery = queryOptions({
  queryKey: ['me'] as const,
  queryFn: () => api<MeRead>('/auth/me'),
});

/** `routed: false` answers at once with estimated travel times. */
export const searchQuery = (params: string, routed: boolean) =>
  queryOptions({
    queryKey: ['places', 'search', params, routed] as const,
    queryFn: ({ signal }) =>
      api<SearchResponse>(`/api/v1/places?${params}${routed ? '' : '&routed=false'}`, { signal }),
    placeholderData: keepPreviousData,
    // The list itself says so when the first load fails.
    meta: { routeError: true },
  });

export const placeQuery = (id: string) =>
  queryOptions({
    queryKey: ['places', 'detail', id] as const,
    queryFn: () => api<PlaceRead>(`/api/v1/places/${id}`),
    meta: { routeError: true },
  });

export const similarQuery = (name: string, lat: number, lon: number) =>
  queryOptions({
    queryKey: ['places', 'similar', name, lat, lon] as const,
    queryFn: () =>
      api<SimilarPlace[]>(`/api/v1/places/similar?${new URLSearchParams({ name, lat: `${lat}`, lon: `${lon}` })}`),
  });

export const categoriesQuery = queryOptions({
  queryKey: ['categories'] as const,
  queryFn: () => api<CategoryRead[]>('/api/v1/categories'),
});

export const tagsQuery = queryOptions({
  queryKey: ['tags'] as const,
  queryFn: () => api<TagRead[]>('/api/v1/tags'),
});

export const collectionsQuery = queryOptions({
  queryKey: ['collections'] as const,
  queryFn: () => api<CollectionSummary[]>('/api/v1/collections'),
});

export const collectionQuery = (id: string) =>
  queryOptions({
    queryKey: ['collections', id] as const,
    queryFn: () => api<CollectionRead>(`/api/v1/collections/${id}`),
    meta: { routeError: true },
  });

// Under 'places', so that every change to a place refreshes it too.
export const unclearMatchesQuery = queryOptions({
  queryKey: ['places', 'unclear'] as const,
  queryFn: () => api<UnclearMatch[]>('/api/v1/matches/unclear'),
});

// Under 'places' for the same reason.
export const reviewQuery = queryOptions({
  queryKey: ['places', 'review'] as const,
  queryFn: () => api<SearchResponse>('/api/v1/places?needs_review=true&sort=name'),
});

export const areasQuery = queryOptions({
  queryKey: ['areas'] as const,
  queryFn: () => api<AreaListing[]>('/api/v1/areas'),
});

export const authSessionsQuery = queryOptions({
  queryKey: ['auth-sessions'] as const,
  queryFn: () => api<AuthSessionRead[]>('/auth/sessions'),
});

export const lookupQuery = (text: string) =>
  queryOptions({
    queryKey: ['lookup', text] as const,
    queryFn: ({ signal }) => api<Candidate[]>(`/api/v1/lookup?${new URLSearchParams({ text })}`, { signal }),
    staleTime: Infinity,
    retry: false,
    // The form says so next to the field and offers other ways.
    meta: { errorToast: false },
  });

/** Only for a finished name: the server behind it forbids asking while someone types. */
export const areaLookupQuery = (text: string) =>
  queryOptions({
    queryKey: ['lookup', 'areas', text] as const,
    queryFn: ({ signal }) => api<AreaRead[]>(`/api/v1/lookup/areas?${new URLSearchParams({ text })}`, { signal }),
    staleTime: Infinity,
    retry: false,
    // The dialog says so itself.
    meta: { errorToast: false },
  });
