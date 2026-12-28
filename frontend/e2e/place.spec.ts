import { expect, test } from './fixtures';

// A one-pixel picture; the server decodes and resizes it like any other.
const PNG = Buffer.from('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAYAAAAfFcSJAAAADUlEQVR42mNk+M9QDwADhgGAWjR9awAAAABJRU5ErkJggg==', 'base64');

test('add a place by looking it up', async ({ page, tag }) => {
  await page.route('**/api/v1/lookup?*', (route) =>
    route.fulfill({
      json: [{ name: `Osteria ${tag}`, address: 'Testweg 1, 10178 Berlin', lat: 52.55, lon: 13.4, timezone: 'Europe/Berlin' }],
    }),
  );
  await page.goto('/places/new');
  await page.getByLabel('Where is it?').fill('Osteria');
  await page.getByRole('list', { name: 'Matches' }).getByRole('button').first().click();
  await expect(page.getByLabel('Name', { exact: true })).toHaveValue(`Osteria ${tag}`);
  await page.getByRole('button', { name: 'Restaurant' }).click();
  await page.getByRole('button', { name: 'Add place' }).click();
  await expect(page.getByRole('heading', { name: `Osteria ${tag}`, level: 1 })).toBeVisible();
  await expect(page.getByRole('article').getByText('Testweg 1, 10178 Berlin')).toBeVisible();
  await expect(page.getByText('No visits yet')).toBeVisible();
});

test('add a place where I stand, even if the address service is down', async ({ page, tag }) => {
  await page.goto('/places/new');
  await page.getByRole('button', { name: 'Add place' }).click();
  await expect(page.getByText('Give the place a name.')).toBeVisible();
  await page.getByRole('button', { name: 'Where I am' }).click();
  await page.getByLabel('Name', { exact: true }).fill(`Here ${tag}`);
  await page.getByRole('button', { name: 'Hike' }).click();
  await page.getByRole('button', { name: 'Add place' }).click();
  await expect(page.getByRole('heading', { name: `Here ${tag}`, level: 1 })).toBeVisible();
  await expect(page.getByRole('link', { name: 'Navigate' })).toHaveAttribute('href', /destination=(52\.5522|Here)/);
});

test('visits count towards the average only with a rating', async ({ page, api, tag }) => {
  const { id } = await api.place({ name: `Visited ${tag}` });
  await page.goto(`/places/${id}`);
  await page.getByRole('link', { name: 'Log visit' }).click();
  await page.getByRole('button', { name: '4 stars' }).click();
  await page.getByLabel('Notes').fill('Great pasta');
  await page.getByRole('button', { name: 'Add a dish' }).click();
  await page.getByLabel('Dish', { exact: true }).fill('Vitello');
  await page.getByRole('button', { name: 'Liked it', exact: true }).click();
  await page.getByRole('button', { name: 'Save visit' }).click();
  await expect(page.getByRole('heading', { name: '1 visit' })).toBeVisible();
  await expect(page.getByText('Great pasta')).toBeVisible();

  await page.getByRole('link', { name: 'Log visit' }).click();
  await page.getByRole('button', { name: 'Yesterday' }).click();
  await page.getByRole('button', { name: 'Save visit' }).click();
  await expect(page.getByRole('heading', { name: '2 visits' })).toBeVisible();
  await expect(page.getByText('Average of 1 rating')).toBeVisible();
  const place = await api.get<{ rating_average: number }>(`/places/${id}`);
  expect(place.rating_average).toBe(4);
});

test('sharing gives friends map links and nothing private', async ({ page, api, tag, isMobile }) => {
  const { id } = await api.place({ name: `Shared ${tag}`, address: 'Testweg 2, 10178 Berlin', notes: 'Secret birthday spot' });
  await api.post(`/places/${id}/visits`, { my_rating: 2, notes: 'Awful service', companions: ['Ben'] });
  await page.addInitScript(() => {
    // Chromium on Linux has no share sheet.
    Object.assign(navigator, { share: async (data: ShareData) => void Object.assign(window, { shared: data.text }) });
  });
  await page.goto(`/places/${id}`);
  await page.getByRole('button', { name: 'Share' }).click();
  const dialog = page.getByRole('dialog', { name: 'Share this place' });
  const text = dialog.getByTestId('share-text');
  await expect(text).toContainText('https://www.google.com/maps/');
  await expect(text).toContainText('https://maps.apple.com/');
  for (const secret of ['birthday', 'Awful', 'Ben', 'localhost', id]) await expect(text).not.toContainText(secret);

  await dialog.getByLabel('Include my note').check();
  await expect(text).toContainText('Secret birthday spot');
  await dialog.getByRole('button', { name: isMobile ? 'Share' : 'Copy' }).click();
  await expect(dialog).toBeHidden();
  const sent = isMobile
    ? await page.evaluate(() => (window as unknown as { shared: string }).shared)
    : await page.evaluate(() => navigator.clipboard.readText());
  expect(sent).toContain(`Shared ${tag}`);
  expect(sent).toContain('Secret birthday spot');
});

test('photos can be added, looked at and deleted', async ({ page, api, tag }) => {
  const { id } = await api.place({ name: `Photo ${tag}` });
  await page.goto(`/places/${id}`);
  await page.locator('input[type=file][multiple]').setInputFiles({ name: 'a.png', mimeType: 'image/png', buffer: PNG });
  await page.getByRole('button', { name: 'Open the cover photo' }).click();
  await expect(page.getByRole('dialog')).toBeVisible();
  await page.getByRole('dialog').getByRole('button', { name: /Delete/ }).click();
  await page.getByRole('dialog', { name: /Delete/ }).getByRole('button', { name: /Delete/ }).click();
  await expect(page.getByRole('button', { name: 'Open the cover photo' })).toBeHidden();
});

test('photos can be arranged, and the first one is the cover', async ({ page, api, tag }) => {
  const { id } = await api.place({ name: `Arranged ${tag}` });
  for (const caption of ['One', 'Two', 'Three']) {
    const multipart = { file: { name: 'a.png', mimeType: 'image/png', buffer: PNG } };
    const headers = { 'X-Requested-With': 'places' };
    const photo = (await (await page.request.post(`/api/v1/places/${id}/photos`, { multipart, headers })).json()) as { id: string };
    expect((await page.request.patch(`/api/v1/photos/${photo.id}`, { data: { caption }, headers })).ok()).toBe(true);
  }
  const captions = async () => (await api.get<{ photos: { caption: string }[] }>(`/places/${id}`)).photos.map(({ caption }) => caption);
  await page.goto(`/places/${id}`);
  await page.getByRole('button', { name: 'Arrange' }).click();
  const entries = page.getByRole('list', { name: 'Photos in order' }).getByRole('listitem');
  await expect(entries).toContainText(['One', 'Two', 'Three']);

  await entries.filter({ hasText: 'Three' }).getByRole('button', { name: 'Use as cover' }).click();
  await expect(entries.first()).toContainText('ThreeCover');
  await expect.poll(captions).toEqual(['Three', 'One', 'Two']);

  await page.getByRole('button', { name: 'Move photo 1' }).focus();
  await page.keyboard.press('Space');
  await page.waitForTimeout(300);
  await page.keyboard.press('ArrowDown');
  await page.waitForTimeout(300);
  await page.keyboard.press('Space');
  await expect.poll(captions).toEqual(['One', 'Three', 'Two']);
  await page.getByRole('button', { name: 'Close' }).click();

  await page.getByRole('button', { name: 'Two', exact: true }).click();
  const viewer = page.getByRole('dialog', { name: 'Photos' });
  await viewer.getByRole('button', { name: 'Use as cover' }).click();
  await expect(viewer.getByRole('button', { name: 'Cover photo' })).toBeDisabled();
  await expect(viewer.getByLabel('Caption')).toHaveValue('Two');
  expect(await captions()).toEqual(['Two', 'One', 'Three']);
});

test('deleting asks first', async ({ page, api, tag }) => {
  const { id } = await api.place({ name: `Gone ${tag}` });
  await page.goto(`/places/${id}/edit`);
  await page.getByRole('button', { name: 'Delete place' }).click();
  await page.getByRole('button', { name: 'Keep' }).click();
  await expect(page.getByRole('heading', { name: 'Edit place' })).toBeVisible();
  await page.getByRole('button', { name: 'Delete place' }).click();
  await page.getByRole('dialog').getByRole('button', { name: 'Delete place' }).click();
  await expect(page.getByText('Place deleted')).toBeVisible();
  expect((await page.request.get(`/api/v1/places/${id}`)).status()).toBe(404);
});

test('setting the pin starts with an overview when no map was seen yet', async ({ page }) => {
  await page.goto('/places/new');
  await page.evaluate(() => localStorage.removeItem('places.map-view'));
  await page.getByRole('button', { name: 'Set the pin on a map' }).click();
  await expect(page.getByRole('region', { name: /Location of the place/ })).toBeVisible();
  await page.getByLabel('Name', { exact: true }).fill('Somewhere');
  await page.getByRole('button', { name: 'Hike' }).click();
  await page.route('**/api/v1/places', (route) =>
    route.request().method() === 'POST' ? route.fulfill({ status: 503, json: { detail: 'down' } }) : route.fallback(),
  );
  const saved = page.waitForRequest((request) => request.method() === 'POST' && request.url().endsWith('/api/v1/places'));
  await page.getByRole('button', { name: 'Add place' }).click();
  const body = (await saved).postDataJSON() as Record<string, unknown>;
  expect(body).toMatchObject({ lat: 50, lon: 10 });
  expect(body).not.toHaveProperty('zoom');
});

test('links to map apps can be pasted', async ({ page, api, tag }) => {
  const place = await api.place({ name: `Laden ${tag}` });
  await page.goto(`/places/${place.id}/edit`);
  await page.getByText('Links to map apps').click();
  await page.getByLabel('Google Maps').fill('https://maps.app.goo.gl/abc');
  await page.getByLabel('OpenStreetMap').fill('https://www.openstreetmap.org/node/42');
  await page.getByRole('button', { name: 'Save changes' }).click();
  await expect(page.getByRole('link', { name: 'Google Maps', exact: true })).toHaveAttribute('href', 'https://maps.app.goo.gl/abc');
  await expect(page.getByRole('link', { name: 'Directions in Google Maps' })).toHaveAttribute('href', /google\.com\/maps\/dir/);
  await page.goto(`/places/${place.id}/edit`);
  await page.getByText('Links to map apps').click();
  await expect(page.getByLabel('OpenStreetMap')).toHaveValue('https://www.openstreetmap.org/node/42');
});

test('a visit remembers what it cost', async ({ page, api, tag }) => {
  const { id } = await api.place({ name: `Bill ${tag}` });
  await page.goto(`/places/${id}`);
  await page.getByRole('link', { name: 'Log visit' }).click();
  await page.getByLabel('What did you spend?').fill('1.200');
  await page.getByRole('button', { name: 'Save visit' }).click();
  await expect(page.getByRole('alert')).toContainText('84.50');
  await page.getByLabel('What did you spend?').fill('84,50');
  await page.getByLabel('Currency').selectOption('CHF');
  await page.getByRole('button', { name: 'Save visit' }).click();
  await expect(page.getByText(/Spent CHF\s84\.50/)).toBeVisible();

  // The next bill on the same trip.
  await page.getByRole('link', { name: 'Log visit' }).click();
  await expect(page.getByLabel('Currency')).toHaveValue('CHF');
});
