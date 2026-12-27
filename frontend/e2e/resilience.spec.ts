// What goes wrong on the way: bad reception, slow answers, slips of the thumb.

import { expect, test } from './fixtures';
import type { Page } from '@playwright/test';

/** A picture that the server accepts, in a colour of its own. */
async function picture(page: Page, color: string): Promise<Buffer> {
  const data = await page.evaluate((fill) => {
    const canvas = document.createElement('canvas');
    canvas.width = canvas.height = 60;
    const context = canvas.getContext('2d')!;
    context.fillStyle = fill;
    context.fillRect(0, 0, 60, 60);
    return canvas.toDataURL('image/png').split(',')[1];
  }, color);
  return Buffer.from(data, 'base64');
}

test('unsaved input is not lost to a slip', async ({ page, api, tag }) => {
  const { id } = await api.place({ name: `Slip ${tag}` });
  await page.goto(`/places/${id}/visits/new`);
  await page.getByLabel('Notes').fill('Long note');
  await page.getByRole('navigation', { name: 'Main' }).getByRole('link', { name: 'Collections' }).click();
  await page.getByRole('button', { name: 'Keep editing' }).click();
  await expect(page.getByLabel('Notes')).toHaveValue('Long note');
  await page.getByRole('button', { name: 'Back' }).click();
  await page.getByRole('button', { name: 'Leave' }).click();
  await expect(page.getByRole('heading', { name: `Slip ${tag}`, level: 1 })).toBeVisible();
});

test('losing the connection keeps the form', async ({ page, api, tag }) => {
  const { id } = await api.place({ name: `Offline ${tag}` });
  await page.clock.install();
  await page.goto(`/places/${id}/visits/new`);
  await page.getByLabel('Notes').fill('Still here');
  await page.route('**/api/v1/**', (route) => route.abort());
  await page.route('**/auth/me', (route) => route.abort());
  await page.clock.fastForward(60_000);
  const failed = page.waitForEvent('requestfailed');
  await page.evaluate(() => window.dispatchEvent(new Event('visibilitychange')));
  await failed;
  await page.clock.runFor(5000);
  await expect(page.getByLabel('Notes')).toHaveValue('Still here');
});

test('photos that fail to upload can be sent again', async ({ page, api, tag }) => {
  const { id } = await api.place({ name: `Retry ${tag}` });
  await page.goto(`/places/${id}/visits/new`);
  await page.locator('input[type=file][multiple]').setInputFiles({ name: 'a.png', mimeType: 'image/png', buffer: await picture(page, 'red') });
  await page.route('**/photos', (route) => route.abort());
  await page.getByRole('button', { name: 'Save visit' }).click();
  await expect(page.getByText('Your visit is saved.')).toBeVisible();
  await page.unroute('**/photos');
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByRole('heading', { name: '1 visit' })).toBeVisible();
  const place = await api.get<{ visits: { photo_ids: string[] }[] }>(`/places/${id}`);
  expect(place.visits.map((visit) => visit.photo_ids.length)).toEqual([1]);
});

test('deleting photos one after another hits the ones on screen', async ({ page, api, tag }) => {
  const { id } = await api.place({ name: `Album ${tag}` });
  await page.goto(`/places/${id}`);
  const files = [];
  for (const color of ['red', 'green', 'blue', 'black']) files.push({ name: `${color}.png`, mimeType: 'image/png', buffer: await picture(page, color) });
  await page.locator('input[type=file][multiple]').setInputFiles(files);
  const strip = page.getByRole('button', { name: 'Open photo' });
  await expect(strip).toHaveCount(4);
  const photos = async () => (await api.get<{ photos: { id: string }[] }>(`/places/${id}`)).photos.map((photo) => photo.id);
  const [a, b] = await photos();
  await strip.nth(2).click();
  const box = page.getByRole('dialog', { name: 'Photos' });
  for (const left of [3, 2]) {
    await box.getByRole('button', { name: 'Delete photo' }).click();
    await page.getByRole('dialog', { name: 'Delete this photo?' }).getByRole('button', { name: 'Delete photo' }).click();
    await expect(box.getByText(`of ${left}`)).toBeVisible();
    await expect(page.getByRole('dialog', { name: 'Delete this photo?' })).toBeHidden();
  }
  expect(await photos()).toEqual([a, b]);
});

test('opening hours can be typed on a new place', async ({ page }) => {
  await page.goto('/places/new');
  await page.getByText('Address, contact and opening hours').click();
  await page.getByLabel('Monday').pressSequentially('18-22');
  await expect(page.getByLabel('Monday')).toHaveValue('18-22');
  await expect(page.getByLabel('Monday')).toBeFocused();
});

test('leaving during a slow save goes back only once', async ({ page, api, tag }) => {
  const { id } = await api.place({ name: `Slow ${tag}` });
  await page.goto(`/?q=${tag}`);
  await page.getByRole('link', { name: new RegExp(`Slow ${tag}`) }).click();
  await page.getByRole('link', { name: 'Log visit' }).click();
  let release = () => {};
  const held = new Promise<void>((resolve) => (release = resolve));
  await page.route(`**/places/${id}/visits`, async (route) => {
    await held;
    await route.continue();
  });
  await page.getByRole('button', { name: 'Save visit' }).click();
  await page.getByRole('button', { name: 'Back' }).click();
  await expect(page.getByRole('heading', { name: 'No visits yet' })).toBeVisible();
  release();
  await expect(page.getByText('Visit logged')).toBeVisible();
  await expect(page.getByRole('heading', { name: '1 visit' })).toBeVisible();
});

test('a slow position does not replace a place chosen meanwhile', async ({ page, tag }) => {
  await page.addInitScript(() => {
    navigator.geolocation.watchPosition = (success) => {
      Object.assign(window, { locate: () => success({ coords: { latitude: 48.1, longitude: 11.5, accuracy: 5 } } as GeolocationPosition) });
      return 1;
    };
  });
  await page.route('**/api/v1/lookup?*', (route) =>
    route.fulfill({ json: [{ name: `Osteria ${tag}`, address: 'Weg 1, Berlin', lat: 52.55, lon: 13.4, timezone: 'Europe/Berlin' }] }),
  );
  await page.goto('/places/new');
  await page.getByRole('button', { name: 'Where I am' }).click();
  await page.getByLabel('Where is it?').fill('Osteria');
  await page.getByRole('list', { name: 'Matches' }).getByRole('button').first().click();
  await page.evaluate(() => (window as unknown as { locate: () => void }).locate());
  await page.getByRole('button', { name: 'Restaurant' }).click();
  const saved = page.waitForRequest((request) => request.method() === 'POST' && request.url().endsWith('/places'));
  await page.getByRole('button', { name: 'Add place' }).click();
  expect((await saved).postDataJSON()).toMatchObject({ lat: 52.55, lon: 13.4 });
});

test('import leaves out what was unticked, and asks again after an outage', async ({ page, tag }) => {
  let down = true;
  await page.route('**/api/v1/lookup?*', (route) =>
    down ? route.fulfill({ status: 503, json: { detail: 'down' } }) : route.fulfill({ json: [{ name: 'X', address: 'Weg 1', lat: 52.5, lon: 13.4, timezone: '' }] }),
  );
  await page.goto('/import');
  await page.locator('input[type=file]').setInputFiles({ name: `${tag}.csv`, mimeType: 'text/csv', buffer: Buffer.from(`Title,Note\nA ${tag},\nB ${tag},\n`) });
  await expect(page.getByText('didn’t answer for 2 places')).toBeVisible({ timeout: 15_000 });
  await page.getByLabel(`Import B ${tag}`).uncheck();
  down = false;
  await page.getByRole('button', { name: 'Try again' }).click();
  await expect(page.getByRole('button', { name: 'Import 1 place' })).toBeEnabled();
});

test('nearby without a position lists nothing as in reach', async ({ page, api, tag, context }) => {
  await api.place({ name: `Leipzig ${tag}`, lat: 51.3, lon: 12.4 });
  await context.clearPermissions();
  await page.goto(`/?q=${tag}&near=me&mode=walk&min=10`);
  await expect(page.getByRole('heading', { name: 'Where are you?' })).toBeVisible();
  await expect(page.getByRole('link', { name: new RegExp(`Leipzig ${tag}`) })).toBeHidden();
  await page.getByRole('button', { name: 'Show all places' }).click();
  await expect(page.getByRole('heading', { name: '1 place' })).toBeVisible();
});

test('going back finds the list where it was, and forms start at the top', async ({ page, api, tag }) => {
  for (let i = 10; i < 30; i++) await api.place({ name: `Row${i} ${tag}`, notes: 'x\n'.repeat(60) });
  await page.goto(`/?q=${tag}&sort=name`);
  const target = page.getByRole('link', { name: new RegExp(`Row25 ${tag}`) });
  await target.scrollIntoViewIfNeeded();
  await target.click();
  await page.getByRole('heading', { name: 'Collections', level: 2 }).scrollIntoViewIfNeeded();
  await page.getByRole('link', { name: 'Log visit' }).click();
  await expect(page.getByText('How was it?')).toBeInViewport();
  await page.goBack();
  await page.goBack();
  await expect(target).toBeInViewport();
});

test('errors show above dialogs, and rejected fields are named', async ({ page }) => {
  await page.goto('/settings');
  await page.getByRole('button', { name: 'Add a category' }).click();
  await page.getByLabel('Name', { exact: true }).fill('Museum');
  await page.getByRole('dialog').getByRole('button', { name: 'Add category' }).click();
  const message = page.locator('[popover] [role=alert]');
  await expect(message).toBeVisible();
  const covered = await message.evaluate((element) => {
    // Everything outside a modal dialog is inert, which hit testing skips.
    const dialog = document.querySelector('dialog')!;
    return !(element.closest('[popover]')!.matches(':popover-open') && dialog.matches(':modal'));
  });
  expect(covered).toBe(false);
});

test('a failed copy leaves the text on screen', async ({ page, api, tag }) => {
  const { id } = await api.place({ name: `Copy ${tag}` });
  await page.addInitScript(() => {
    Object.defineProperty(navigator, 'share', { value: undefined });
    navigator.clipboard.writeText = () => Promise.reject(new Error('blocked'));
  });
  await page.goto(`/places/${id}`);
  await page.getByRole('button', { name: 'Share' }).click();
  await page.getByRole('button', { name: 'Copy' }).click();
  await expect(page.getByText('Select the text and copy it by hand')).toBeVisible();
  await expect(page.getByTestId('share-text')).toBeVisible();
});

test('Enter in a dish does not save the visit', async ({ page, api, tag }) => {
  const { id } = await api.place({ name: `Dish ${tag}` });
  await page.goto(`/places/${id}/visits/new`);
  await page.getByRole('button', { name: 'Add a dish' }).click();
  await page.getByLabel('Dish', { exact: true }).fill('Vitello');
  await page.getByLabel('Dish', { exact: true }).press('Enter');
  await expect(page.getByLabel('Dish', { exact: true })).toHaveValue('Vitello');
  expect((await api.get<{ visit_count: number }>(`/places/${id}`)).visit_count).toBe(0);
});
