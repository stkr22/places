import type { Page } from '@playwright/test';

import { expect, test } from './fixtures';

test('search, filters and the way back live in the URL', async ({ page, api, tag }) => {
  await api.place({ name: `Trattoria ${tag}`, tags: ['italian'] });
  await api.place({ name: `Bar ${tag}`, category: 'Bar' });
  await page.goto('/');
  await page.getByRole('searchbox', { name: 'Search your places' }).fill(tag);

  await page.getByRole('button', { name: 'Filters' }).click();
  const dialog = page.getByRole('dialog', { name: 'Filters' });
  await dialog.getByRole('button', { name: 'Bar', exact: true }).click();
  await dialog.getByRole('button', { name: 'Show places' }).click();
  await expect(page.getByRole('heading', { name: '1 place' })).toBeVisible();

  await page.reload();
  await expect(page.getByRole('heading', { name: '1 place' })).toBeVisible();
  await page.goBack();
  await expect(page.getByRole('heading', { name: '2 places' })).toBeVisible();
});

type Found = { results: { name: string; travel: unknown; time_unknown: boolean }[]; travel_unavailable: boolean };

/** No travel-time server runs here. `answer` changes what the app gets once the times are there. */
async function withTravelTimes(page: Page, answer: (found: Found) => Found, wait = Promise.resolve()) {
  await page.route('**/auth/me', async (route) => {
    const response = await route.fetch();
    await route.fulfill({ response, json: { ...((await response.json()) as object), travel_times: true } });
  });
  await page.route(/api\/v1\/places\?.*mode=/, async (route) => {
    const response = await route.fetch();
    const found = (await response.json()) as Found;
    if (route.request().url().includes('routed=false')) return route.fulfill({ json: found });
    await wait;
    await route.fulfill({ json: answer(found) });
  });
}

test('nearby shows calculated times, and distances until they are there', async ({ page, api, tag }) => {
  await api.place({ name: `Near ${tag}`, lat: 52.554, lon: 13.395 });
  await api.place({ name: `Detour ${tag}`, lat: 52.556, lon: 13.395 });
  await api.place({ name: `Island ${tag}`, lat: 52.558, lon: 13.395 });
  await api.place({ name: `Far ${tag}`, lat: 52.9, lon: 13.7 });
  let arrive = () => {};
  const arrived = new Promise<void>((resolve) => (arrive = resolve));
  await withTravelTimes(
    page,
    ({ results, ...rest }) => ({
      ...rest,
      travel_unavailable: false,
      results: results
        .filter(({ name }) => !name.startsWith('Detour'))
        .map((place) => (place.name.startsWith('Near') ? { ...place, travel: { minutes: 7, borderline: false }, time_unknown: false } : place)),
    }),
    arrived,
  );
  await page.goto(`/?q=${tag}`);
  await expect(page.getByRole('heading', { name: '4 places' })).toBeVisible();
  await page.getByRole('button', { name: 'Nearby' }).click();
  const dialog = page.getByRole('dialog');
  await dialog.getByRole('button', { name: 'On foot' }).click();
  await dialog.getByRole('button', { name: 'Show places' }).click();
  await expect(page.getByRole('heading', { name: 'Checking routes' })).toBeVisible();
  await expect(page.getByRole('link', { name: new RegExp(`Detour ${tag}.* m$`) })).toBeVisible();
  await expect(page.getByText(/\d min$|time unknown/).filter({ visible: true })).toHaveCount(0);
  arrive();
  await expect(page.getByRole('heading', { name: '2 places' })).toBeVisible();
  await expect(page.getByRole('link', { name: new RegExp(`Near ${tag}.*7 min`) })).toBeVisible();
  await expect(page.getByRole('link', { name: new RegExp(`Island ${tag}.* m.*time unknown`) })).toBeVisible();
});

test('without travel times the app says so instead of guessing', async ({ page, api, tag }) => {
  await api.place({ name: `Near ${tag}`, lat: 52.554, lon: 13.395 });
  await withTravelTimes(page, (found) => found);
  await page.goto(`/?q=${tag}&near=52.5522,13.3939&mode=transit&min=30`);
  await expect(page.getByText('Travel times aren’t available right now.')).toBeVisible();
  await expect(page.getByRole('link', { name: new RegExp(`Near ${tag}.*time unknown`) })).toBeVisible();
});

test('without a travel-time server only the radius is on offer', async ({ page }) => {
  await page.goto('/');
  await page.getByRole('button', { name: 'Nearby' }).click();
  const dialog = page.getByRole('dialog');
  for (const name of ['On foot', 'Bike', 'Transit', 'Car']) await expect(dialog.getByRole('button', { name })).toBeDisabled();
  await expect(dialog.getByRole('button', { name: 'Radius' })).toHaveAttribute('aria-pressed', 'true');
  await expect(dialog.getByText('isn’t set up')).toBeVisible();
});

test('without permission the app says how to get a position', async ({ page, context }) => {
  await context.clearPermissions();
  await page.goto('/');
  await page.getByRole('button', { name: 'Show my position' }).click();
  await expect(page.getByRole('alert')).toBeVisible();
});

test('nothing found offers the way out', async ({ page }) => {
  await page.goto('/?q=nosuchplaceanywhere');
  await expect(page.getByRole('heading', { name: 'Nothing found' })).toBeVisible();
  await page.getByRole('button', { name: 'Clear all filters' }).click();
  await expect(page).toHaveURL(/\/$/);
});

test('a pin opens its place', async ({ page, api, tag }) => {
  await api.place({ name: `Pin ${tag}`, lat: 52.6, lon: 13.3 });
  await page.goto(`/?q=${tag}`);
  await expect(page.getByRole('heading', { name: '1 place' })).toBeVisible();
  const map = page.getByTestId('map');
  await expect(map).toHaveAttribute('data-styled', 'true');
  const box = (await map.boundingBox())!;
  const phone = page.viewportSize()!.width < 768;
  // The view is centred on the only result, within the part that nothing covers.
  const y = phone ? (150 + box.height - 188) / 2 : (60 + box.height - 50) / 2;
  await expect(async () => {
    await page.mouse.click(box.x + box.width / 2, box.y + y - 15);
    await expect(page.getByRole('heading', { name: `Pin ${tag}`, level: 1 })).toBeVisible({ timeout: 700 });
  }).toPass({ timeout: 10_000 });
});

test('the sheet opens by tap and by drag', async ({ page, isMobile }) => {
  test.skip(!isMobile, 'Only phones have the sheet');
  await page.goto('/?q=nosuchplaceanywhere');
  await expect(page.getByTestId('sheet')).toHaveAttribute('data-stop', 'half');
  await page.getByRole('button', { name: 'Show more of the list' }).click();
  const sheet = page.getByTestId('sheet');
  await expect(sheet).toHaveAttribute('data-stop', 'full');
  await page.waitForTimeout(400);
  const handle = (await page.getByRole('button', { name: 'Show the map' }).boundingBox())!;
  await page.mouse.move(200, handle.y + 10);
  await page.mouse.down();
  await page.mouse.move(200, handle.y + 500, { steps: 8 });
  await page.mouse.up();
  await expect(sheet).toHaveAttribute('data-stop', 'peek');
  await page.getByRole('button', { name: 'Show more of the list' }).press('Enter');
  await expect(sheet).toHaveAttribute('data-stop', 'half');
});

test('filters leave the view alone, a collection and the button move it', async ({ page, api, tag }) => {
  const near = await api.place({ name: `Nah ${tag}`, lat: 52.55, lon: 13.39 });
  const far = await api.place({ name: `Fern ${tag}`, lat: 48.14, lon: 11.57 });
  const { id } = await api.post<{ id: string }>('/collections', { name: `Reise ${tag}` });
  await page.request.put(`/api/v1/collections/${id}/places`, { data: { place_ids: [near.id, far.id] }, headers: { 'X-Requested-With': 'places' } });
  const zoom = () => page.evaluate(() => (JSON.parse(localStorage.getItem('places.map-view')!) as { zoom: number }).zoom);
  const start = async (path: string) => {
    await page.goto('/settings');
    await page.evaluate(() => localStorage.setItem('places.map-view', JSON.stringify({ center: [13.39, 52.55], zoom: 14 })));
    await page.goto(path);
    await expect(page.getByTestId('map')).toHaveAttribute('data-styled', 'true');
  };

  await start('/');
  await page.getByLabel('Search your places').fill(tag);
  await expect(page.getByRole('heading', { name: '2 places' })).toBeVisible();
  await page.getByRole('button', { name: 'Explore' }).click();
  await expect(page).toHaveURL(/explore/);
  await page.waitForTimeout(800);
  expect(await zoom()).toBe(14);
  await page.getByRole('button', { name: 'Show all results on the map' }).click();
  await expect.poll(zoom).toBeLessThan(9);

  // Nothing of it is in view, so the map has to move.
  await start('/');
  await page.getByLabel('Search your places').fill(`Fern ${tag}`);
  await expect.poll(zoom).toBeGreaterThan(14.5);

  await start(`/?collection=${id}`);
  await expect.poll(zoom).toBeLessThan(9);
});

test('a city limits the places to a radius around it', async ({ page, api, tag }) => {
  await api.place({ name: `Mitte ${tag}`, lat: 53.55, lon: 10 });
  await api.place({ name: `Umland ${tag}`, lat: 53.55, lon: 10.4 });
  await page.route('**/api/v1/lookup?*', (route) =>
    route.fulfill({ json: [{ name: 'Musterstadt', kind: 'City', address: 'Deutschland', lat: 53.55, lon: 10, timezone: 'Europe/Berlin' }] }),
  );
  await page.goto(`/?q=${tag}`);
  await page.getByRole('button', { name: 'Nearby' }).click();
  await page.getByLabel('An address or city').fill('Muster');
  await page.getByRole('button', { name: 'Musterstadt City Deutschland' }).click();
  await page.getByRole('button', { name: 'Show places' }).click();
  await expect(page.getByRole('button', { name: 'Musterstadt, 15 km' })).toBeVisible();
  await expect(page.getByRole('heading', { name: '1 place' })).toBeVisible();

  await page.getByRole('button', { name: 'Musterstadt, 15 km' }).click();
  await page.getByLabel('Distance at most').fill('7');
  await page.getByRole('button', { name: 'Show places' }).click();
  await expect(page.getByRole('heading', { name: '2 places' })).toBeVisible();
  await page.reload();
  await expect(page.getByRole('button', { name: 'Musterstadt, 50 km' })).toBeVisible();
});

/** The backend tests cover the borders themselves; here, "Drin" lies within them and it matters what is asked for. */
async function withRegion(page: Page, known: boolean) {
  const area = { id: 'relation/1', name: 'Musterstadt', full_name: 'Musterstadt, Deutschland', kind: 'City' };
  await page.route('**/api/v1/areas', (route) => route.fulfill({ json: known ? [{ ...area, aliases: ['musterstadt'], fetched_at: '2025-03-01T12:00:00Z' }] : [] }));
  await page.route('**/api/v1/lookup/areas?*', (route) => route.fulfill({ json: route.request().url().includes('Muster') ? [area] : [] }));
  await page.route(/api\/v1\/places\?.*area=/, async (route) => {
    const url = new URL(route.request().url());
    expect(url.searchParams.get('area')).toBe('relation/1');
    url.searchParams.delete('area');
    const response = await route.fetch({ url: url.toString() });
    const answer = (await response.json()) as { results: { name: string }[] };
    await route.fulfill({ json: { ...answer, results: answer.results.filter(({ name }) => name.startsWith('Drin')) } });
  });
}

test('a region combines with a text and with nearby', async ({ page, api, tag }) => {
  await api.place({ name: `Drin ${tag}` });
  await api.place({ name: `Drin Fern ${tag}`, lat: 48.14, lon: 11.57 });
  await api.place({ name: `Draußen ${tag}` });
  await withRegion(page, false);
  await page.goto(`/?q=${tag}`);
  await expect(page.getByRole('heading', { name: '3 places' })).toBeVisible();
  await page.getByRole('button', { name: 'Region', exact: true }).click();
  const dialog = page.getByRole('dialog', { name: 'Which region?' });
  await dialog.getByRole('searchbox').fill('Nirgendwo');
  await dialog.getByRole('button', { name: 'Search' }).click();
  await expect(dialog.getByText('No region found.')).toBeVisible();
  await dialog.getByRole('searchbox').fill('Muster');
  await dialog.getByRole('searchbox').press('Enter');
  await dialog.getByRole('list', { name: 'Found' }).getByRole('button', { name: 'Musterstadt City' }).click();
  await expect(page.getByRole('heading', { name: '2 places' })).toBeVisible();
  await expect(page.getByRole('searchbox', { name: 'Search your places' })).toHaveValue(tag);
  await page.reload();
  await expect(page.getByRole('heading', { name: '2 places' })).toBeVisible();

  await page.getByRole('button', { name: 'Nearby' }).click();
  await page.getByRole('button', { name: 'Radius' }).click();
  await page.getByRole('button', { name: 'Show places' }).click();
  await expect(page.getByRole('heading', { name: '1 place' })).toBeVisible();

  await page.getByRole('button', { name: 'Musterstadt', exact: true }).click();
  await page.getByRole('button', { name: 'Turn off' }).click();
  await expect(page.getByRole('heading', { name: '2 places' })).toBeVisible();
  await expect(page.getByRole('link', { name: `Draußen ${tag}` })).toBeVisible();
});

test('a region typed into the search is offered as a filter', async ({ page, api, tag }) => {
  await api.place({ name: `Drin ${tag}` });
  await api.place({ name: `Draußen ${tag}` });
  await withRegion(page, true);
  await page.goto('/');
  const search = page.getByRole('searchbox', { name: 'Search your places' });
  await search.fill(`${tag} MUSTERSTADT`);
  await page.getByRole('button', { name: 'Only in Musterstadt' }).click();
  await expect(search).toHaveValue(tag);
  await expect(page.getByRole('heading', { name: '1 place' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Only in Musterstadt' })).toBeHidden();
  await expect(page.getByRole('button', { name: 'Musterstadt', exact: true })).toHaveAttribute('aria-pressed', 'true');
});

test('a bookmark from when regions belonged to nearby still works', async ({ page, api, tag }) => {
  await api.place({ name: `Drin ${tag}` });
  await api.place({ name: `Draußen ${tag}` });
  await withRegion(page, true);
  await page.goto(`/?q=${tag}&near=53.55,10&mode=area&area=relation/1&at=Musterstadt`);
  await expect(page.getByRole('heading', { name: '1 place' })).toBeVisible();
  await expect(page.getByRole('button', { name: 'Musterstadt', exact: true })).toHaveAttribute('aria-pressed', 'true');
  await expect(page.getByRole('button', { name: 'Nearby' })).toHaveAttribute('aria-pressed', 'false');
});

test('filter by price level', async ({ page, api, tag }) => {
  const { id } = await api.place({ name: `Imbiss ${tag}` });
  await api.place({ name: `Sterne ${tag}`, price_level: 4 });
  await page.goto(`/places/${id}/edit`);
  await expect(page.getByText('Per person: under €15, €15–30, €30–60, over €60.')).toBeVisible();
  await page.getByRole('button', { name: 'Price level 1 of 4' }).click();
  await page.getByRole('button', { name: 'Save changes' }).click();
  await expect(page.getByRole('article').getByRole('img', { name: 'Price level 1 of 4' })).toHaveAttribute('title', 'under €15 per person');

  await page.goto(`/?q=${tag}`);
  await expect(page.getByRole('heading', { name: '2 places' })).toBeVisible();
  await page.getByRole('button', { name: 'Filters' }).click();
  await page.getByRole('button', { name: 'Price level 1 of 4' }).click();
  await page.getByRole('button', { name: 'Show places' }).click();
  await expect(page.getByRole('heading', { name: '1 place' })).toBeVisible();
  await expect(page.getByRole('link', { name: `Imbiss ${tag}` })).toBeVisible();
});
