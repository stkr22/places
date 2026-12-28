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
  await expect(page.getByText('Last checked today')).toBeVisible();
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
  await page.getByRole('link', { name: /^\d+ places? needs? a look/ }).click();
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

test('newer hours elsewhere are compared and settled', async ({ page, api, tag }) => {
  const evenings = Object.fromEntries(WEEK.map((day) => [day, [{ open: '18:00', close: '22:00' }]]));
  const places = await Promise.all(['Alt', 'Neu'].map((name) => api.place({ name: `${name} ${tag}`, opening_hours: evenings, hours_checked_on: '2025-01-01' })));
  const report = await worker(page.request, tag);
  for (const { id } of places) {
    await report(id, { status: 'linked', external_id: 'node/1', source_date: '2025-03-01T00:00:00Z', values: { opening_hours: { text: '24/7', week: always } } });
  }
  const decide = async (name: string, button: string) => {
    await page.goto('/review');
    await page.getByRole('link', { name: `${name} ${tag}` }).click();
    const dialog = page.getByRole('dialog', { name: 'Needs a look' });
    await expect(dialog.getByText('Yours. Last checked 1 Jan 2025')).toBeVisible();
    await expect(dialog.getByText('According to OpenStreetMap, 1 Mar 2025')).toBeVisible();
    await dialog.getByRole('button', { name: button }).click();
    await expect(dialog).toBeHidden();
    await expect(page.getByRole('button', { name: 'Something wrong?' })).toBeVisible();
  };
  await decide('Alt', 'Mine are right');
  await decide('Neu', 'Use these');
  const stored = await Promise.all(places.map(({ id }) => api.get<{ opening_hours: { mon: { open: string }[] } }>(`/places/${id}`)));
  expect(stored.map(({ opening_hours: { mon } }) => mon[0]?.open)).toEqual(['18:00', '00:00']);
});

test('a place can be flagged on the go and settled later', async ({ page, api, tag }) => {
  const place = await api.place({ name: `Fraglich ${tag}` });
  await page.goto(`/places/${place.id}`);
  await page.getByRole('button', { name: 'Something wrong?' }).click();
  await page.getByLabel('Flag it for later').fill(`Moved ${tag}`);
  await page.getByRole('button', { name: 'Flag this place' }).click();
  await expect(page.getByRole('dialog')).toBeHidden();
  await page.goto('/review');
  await page.getByRole('link', { name: `Moved ${tag}` }).click();
  await page.getByRole('button', { name: 'It’s settled' }).click();
  await expect(page.getByRole('dialog')).toBeHidden();
  await page.goto('/review');
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  await expect(page.getByText(`Moved ${tag}`)).toBeHidden();
});

test('a closed place is flagged and stays', async ({ page, api, tag }) => {
  const place = await api.place({ name: `Gone ${tag}` });
  await (await worker(page.request, tag))(place.id, { status: 'linked', external_id: 'node/1', values: { closed_permanently: true } });
  await page.goto(`/places/${place.id}`);
  await expect(page.getByText('closed for good')).toBeVisible();
});

test('a place can be closed for now or for good', async ({ page, api, tag }) => {
  const place = await api.place({ name: `Umbau ${tag}`, tags: [tag] });
  await page.goto(`/places/${place.id}`);
  const open = () => page.getByRole('button', { name: /Something wrong|Needs a look/ }).click();
  const close = async (name: string) => {
    await page.getByRole('dialog').getByRole('button', { name }).click();
    await expect(page.getByRole('dialog')).toBeHidden();
  };
  const year = new Date().getFullYear() + 1;
  await open();
  await page.getByLabel('Opens again on').fill(`${year}-03-01`);
  await close('Closed for now');
  await expect(page.getByRole('status').filter({ hasText: `Closed until 1 Mar ${year}` })).toBeVisible();

  // The day has come.
  const headers = { 'X-Requested-With': 'places' };
  expect((await page.request.patch(`/api/v1/places/${place.id}`, { data: { reopens_on: '2026-01-01' }, headers })).ok()).toBe(true);
  await page.goto('/review');
  await page.getByRole('link', { name: `Umbau ${tag}` }).click();
  await expect(page.getByRole('heading', { name: 'Is it open again?' })).toBeVisible();
  await close('Closed for good');
  await expect(page.getByText('Closed for good', { exact: true })).toBeVisible();

  await page.goto(`/?tag=${tag}`);
  const row = page.getByRole('link', { name: `Umbau ${tag}` });
  await expect(page.getByText('No place matches these filters.')).toBeVisible();
  await expect(row).toBeHidden();
  await page.getByRole('button', { name: /^Filters/ }).click();
  await page.getByRole('button', { name: 'Show those closed for good' }).click();
  await page.getByRole('button', { name: 'Show places' }).click();
  await expect(row).toContainText('Closed for good');
});
