import type { APIRequestContext } from '@playwright/test';

import { expect, test } from './fixtures';

const WEEK = ['mon', 'tue', 'wed', 'thu', 'fri', 'sat', 'sun'];
const always = Object.fromEntries(WEEK.map((day) => [day, [{ open: '00:00', close: '24:00' }]]));

/** Reports as the worker does, with a token of its kind. */
async function worker(request: APIRequestContext, name: string) {
  const headers = { 'X-Requested-With': 'places' };
  const { token } = (await (await request.post('/auth/api-token', { data: { name, kind: 'worker' }, headers })).json()) as { token: string };
  return async (placeId: string, data: object) => {
    const answer = await request.put(`/api/v1/worker/osm/places/${placeId}`, { data, headers: { Authorization: `Bearer ${token}`, Cookie: '' } });
    expect(answer.status(), await answer.text()).toBe(204);
  };
}

test('hours from OpenStreetMap show their source, and own hours replace them', async ({ page, api, tag }) => {
  const place = await api.place({ name: `Trattoria ${tag}` });
  const report = await worker(page.request, tag);
  await report(place.id, {
    status: 'linked',
    external_id: 'node/1',
    source_url: 'https://www.openstreetmap.org/node/1',
    source_date: '2025-03-01T00:00:00Z',
    values: { opening_hours: { text: '24/7', week: always }, website: 'https://trattoria.example', tags: ['italian'],
      description: { text: 'Open since 1906.', author: 'Wikipedia', url: 'https://wiki.example/t' }, reviews_url: 'https://www.reviews.example/1' },
  });
  await page.goto(`/places/${place.id}`);
  await expect(page.getByRole('link', { name: 'italian' })).toBeVisible();
  await expect(page.getByRole('link', { name: 'trattoria.example' })).toBeVisible();
  await expect(page.getByText('Open since 1906.')).toBeVisible();
  await expect(page.getByRole('link', { name: 'Wikipedia' })).toHaveAttribute('href', 'https://wiki.example/t');
  await expect(page.getByRole('link', { name: 'Reviews on reviews.example' })).toBeVisible();
  await page.getByRole('region', { name: 'Practical information' }).getByText('Open now').click();
  await expect(page.getByText('According to OpenStreetMap, 1 Mar 2025')).toBeVisible();
  await page.getByRole('button', { name: 'Check again' }).click();
  await expect(page.getByText('New hours arrive within some minutes')).toBeVisible();

  await page.request.patch(`/api/v1/places/${place.id}`, { data: { opening_hours: always }, headers: { 'X-Requested-With': 'places' } });
  await page.reload();
  await page.getByRole('region', { name: 'Practical information' }).getByText('Open now').click();
  await expect(page.getByText('Monday')).toBeVisible();
  await expect(page.getByText('According to')).toBeHidden();
});

test('an unclear match is settled with one tap', async ({ page, api, tag }) => {
  const place = await api.place({ name: `Kornblume ${tag}` });
  const report = await worker(page.request, tag);
  const candidates = [
    { external_id: 'node/1', name: `Haupthaus ${tag}`, detail: 'deli', distance_m: 10 },
    { external_id: 'node/2', name: `Café ${tag}`, detail: 'cafe', distance_m: 19 },
  ];
  await report(place.id, { status: 'unclear', candidates });
  await page.goto('/settings');
  await page.getByRole('link', { name: /^Confirm \d+ place/ }).click();
  await page.getByRole('button', { name: `Café ${tag}` }).click();
  await expect(page.getByRole('link', { name: place.name })).toBeHidden();
  const { matches } = await api.get<{ matches: { status: string; external_id: string }[] }>(`/places/${place.id}`);
  expect(matches).toMatchObject([{ status: 'linked', external_id: 'node/2' }]);
});

test('a place that needs a look says so and asks on request', async ({ page, api, tag }) => {
  const place = await api.place({ name: `Zweifel ${tag}` });
  const report = await worker(page.request, tag);
  await report(place.id, { status: 'unclear', candidates: [{ external_id: 'node/1', name: `Doppel ${tag}`, detail: 'cafe', distance_m: 10 }] });
  await page.goto(`/?q=${tag}`);
  const row = page.getByRole('link', { name: place.name });
  await expect(row.getByRole('img', { name: 'Needs a look' })).toBeVisible();
  await row.click();
  await expect(page.getByRole('heading', { name: place.name, level: 1 })).toBeVisible();
  await expect(page.getByText(`Doppel ${tag}`)).toBeHidden();
  await page.getByRole('button', { name: 'Needs a look' }).click();
  await page.getByRole('dialog').getByRole('button', { name: `Doppel ${tag}` }).click();
  await expect(page.getByRole('dialog')).toBeHidden();
  await expect(page.getByRole('button', { name: 'Needs a look' })).toBeHidden();
});

test('a closed place is flagged and stays', async ({ page, api, tag }) => {
  const place = await api.place({ name: `Gone ${tag}` });
  await (await worker(page.request, tag))(place.id, { status: 'linked', external_id: 'node/1', values: { closed_permanently: true } });
  await page.goto(`/places/${place.id}`);
  await expect(page.getByText('closed for good')).toBeVisible();
});
