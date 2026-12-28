// Writes. Places, categories, tags and collections show parts of each other
// (counts, names, covers), so every change to them refreshes all four.

import { queryClient } from './queryClient';
import { api, jsonBody } from './client';
import type { AreaListing, ImportItem, ImportResult, PhotoRead, PlaceInput, PlaceRead, VisitInput, VisitLogged, VisitRead } from './types';

export async function refreshPlaces(): Promise<void> {
  // Not awaited: with "nearby" on, the map's search can take 20 seconds, and nothing that follows a save shows it.
  void queryClient.invalidateQueries({ queryKey: ['places', 'search'] });
  await Promise.all([
    queryClient.invalidateQueries({ predicate: ({ queryKey }) => queryKey[0] === 'places' && queryKey[1] !== 'search' }),
    ...['categories', 'tags', 'collections'].map((key) => queryClient.invalidateQueries({ queryKey: [key] })),
  ]);
}

async function write<T>(method: string, path: string, body?: unknown): Promise<T> {
  const result = await api<T>(path, { method, ...(body === undefined ? {} : jsonBody(body)) });
  await refreshPlaces();
  return result;
}

/** Deleted records must leave the cache first: refreshing them would only fetch a 404. */
function forgetPlace(id: string): void {
  queryClient.removeQueries({ queryKey: ['places', 'detail', id] });
}

export const savePlace = (id: string | undefined, input: PlaceInput) =>
  id ? write<PlaceRead>('PATCH', `/api/v1/places/${id}`, input) : write<PlaceRead>('POST', '/api/v1/places', input);

export async function deletePlace(id: string): Promise<void> {
  await api<void>(`/api/v1/places/${id}`, { method: 'DELETE' });
  forgetPlace(id);
  await refreshPlaces();
}

/** Null means that none of the proposed entries is this place. */
export const decideMatch = (placeId: string, provider: string, externalId: string | null) =>
  write<void>('PUT', `/api/v1/places/${placeId}/matches/${provider}`, { external_id: externalId });
export const requestRefresh = (placeId: string) => write<void>('POST', `/api/v1/places/${placeId}/refresh`);

export const logVisit = (placeId: string, input: VisitInput) =>
  write<VisitLogged>('POST', `/api/v1/places/${placeId}/visits`, input);
export const updateVisit = (id: string, input: VisitInput) => write<VisitRead>('PATCH', `/api/v1/visits/${id}`, input);
export const deleteVisit = (id: string) => write<void>('DELETE', `/api/v1/visits/${id}`);

/** Leaves refreshing to the caller, who usually uploads several. */
export function uploadPhoto(placeId: string, file: Blob, visitId?: string): Promise<PhotoRead> {
  const form = new FormData();
  form.set('file', file, 'photo.jpg');
  if (visitId) form.set('visit_id', visitId);
  return api<PhotoRead>(`/api/v1/places/${placeId}/photos`, { method: 'POST', body: form });
}
export const updatePhoto = (id: string, input: { caption: string }) =>
  write<PhotoRead>('PATCH', `/api/v1/photos/${id}`, input);
/** The first one is the cover. */
export const orderPhotos = (placeId: string, photoIds: string[]) =>
  write<void>('PUT', `/api/v1/places/${placeId}/photos/order`, { photo_ids: photoIds });
export const deletePhoto = (id: string) => write<void>('DELETE', `/api/v1/photos/${id}`);

export interface CategoryInput {
  name: string;
  icon: string;
  color: string;
}
export const saveCategory = (id: string | undefined, input: CategoryInput) =>
  write<void>(id ? 'PATCH' : 'POST', `/api/v1/categories${id ? `/${id}` : ''}`, input);
export const deleteCategory = (id: string) => write<void>('DELETE', `/api/v1/categories/${id}`);

export const createCollection = (name: string) => write<{ id: string }>('POST', '/api/v1/collections', { name });
export const updateCollection = (id: string, input: { name?: string; description?: string; parent_id?: string | null }) =>
  write<void>('PATCH', `/api/v1/collections/${id}`, input);
export async function deleteCollection(id: string): Promise<void> {
  await api<void>(`/api/v1/collections/${id}`, { method: 'DELETE' });
  queryClient.removeQueries({ queryKey: ['collections', id] });
  await refreshPlaces();
}
export const orderCollection = (id: string, placeIds: string[]) =>
  write<void>('PUT', `/api/v1/collections/${id}/places`, { place_ids: placeIds });
export const setInCollection = (id: string, placeId: string, member: boolean) =>
  write<void>(member ? 'PUT' : 'DELETE', `/api/v1/collections/${id}/places/${placeId}`);

export const importPlaces = (items: ImportItem[], collection: string) =>
  write<ImportResult>('POST', '/api/v1/import', { items, collection });

export async function reloadAreas(): Promise<void> {
  queryClient.setQueryData(['areas'], await api<AreaListing[]>('/api/v1/areas/reload', { method: 'POST' }));
  // New borders may hold other places.
  void queryClient.invalidateQueries({ queryKey: ['places', 'search'] });
}

export async function createToken(name: string, kind: 'api' | 'worker' = 'api'): Promise<string> {
  const { token } = await api<{ token: string }>('/auth/api-token', { method: 'POST', ...jsonBody({ name, kind }) });
  await queryClient.invalidateQueries({ queryKey: ['auth-sessions'] });
  return token;
}
export async function revokeSession(id: string): Promise<void> {
  await api<void>(`/auth/sessions/${id}`, { method: 'DELETE' });
  await queryClient.invalidateQueries({ queryKey: ['auth-sessions'] });
}
