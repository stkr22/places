import { expect, test } from './fixtures';

test('a token is shown once and can be revoked', async ({ page, tag }) => {
  await page.goto('/settings');
  await page.getByLabel('Name of the new token').fill(`Agent ${tag}`);
  await page.getByRole('button', { name: 'Create token' }).click();
  const token = (await page.getByTestId('token').innerText()).trim();
  const useToken = () => page.request.get('/api/v1/places', { headers: { Authorization: `Bearer ${token}`, Cookie: '' } });
  expect((await useToken()).status()).toBe(200);
  await page.getByRole('button', { name: 'Close' }).click();
  await expect(page.getByTestId('token')).toBeHidden();

  await page.getByRole('listitem').filter({ hasText: `Agent ${tag}` }).getByRole('button', { name: 'Revoke' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Revoke' }).click();
  await expect(page.getByRole('listitem').filter({ hasText: `Agent ${tag}` })).toBeHidden();
  expect((await useToken()).status()).toBe(401);
});

test('import a Google export after checking it', async ({ page, tag }) => {
  await page.goto('/import');
  const feature = (name: string, lon: number) => ({
    type: 'Feature',
    geometry: { type: 'Point', coordinates: [lon, 52.56] },
    properties: { date: '2024-05-01T10:00:00Z', location: { name, address: 'Testweg 3, Berlin', country_code: 'DE' } },
  });
  const content = { type: 'FeatureCollection', features: [feature(`Saved ${tag}`, 13.31), feature(`Unwanted ${tag}`, 13.35)] };
  await page.locator('input[type=file]').setInputFiles({
    name: 'Saved Places.json',
    mimeType: 'application/json',
    buffer: Buffer.from(JSON.stringify(content)),
  });
  await page.getByLabel(`Import Unwanted ${tag}`).uncheck();
  await page.getByRole('button', { name: 'Import 1 place' }).click();
  await expect(page.getByText('1 place added')).toBeVisible();
  await page.goto(`/?q=${tag}`);
  await expect(page.getByRole('heading', { name: '1 place' })).toBeVisible();
});

test('borders can be reloaded', async ({ page }) => {
  const area = { id: 'relation/1', name: 'Musterstadt', full_name: 'Musterstadt, Deutschland', aliases: [], fetched_at: '2025-03-01T12:00:00Z' };
  await page.route('**/api/v1/areas', (route) => route.fulfill({ json: [area] }));
  await page.route('**/api/v1/areas/reload', (route) => route.fulfill({ json: [{ ...area, fetched_at: '2025-04-02T12:00:00Z' }] }));
  await page.goto('/settings');
  await expect(page.getByText('Musterstadt. Loaded from OpenStreetMap 1 Mar 2025.')).toBeVisible();
  await page.getByRole('button', { name: 'Reload borders' }).click();
  await expect(page.getByText('OpenStreetMap 2 Apr 2025.')).toBeVisible();
});
