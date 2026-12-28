import { expect, test } from './fixtures';

test('the navigation leads to every page', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('region', { name: 'Map' })).toBeVisible();
  const menu = page.getByRole('navigation', { name: 'Main' });
  await menu.getByRole('link', { name: 'Collections' }).click();
  await expect(page.getByRole('heading', { name: 'Collections', level: 1 })).toBeVisible();
  await menu.getByRole('link', { name: 'Settings' }).click();
  await expect(page.getByText('Signed in as Demo User')).toBeVisible();
  await menu.getByRole('link', { name: 'Add' }).click();
  await expect(page.getByRole('heading', { name: 'Add a place' })).toBeVisible();
});

test('unknown pages and places explain themselves', async ({ page }) => {
  await page.goto('/no-such-page');
  await expect(page.getByText("This page doesn't exist.")).toBeVisible();
  await page.goto('/places/00000000-0000-4000-8000-000000000000');
  await expect(page.getByText("This place doesn't exist (any more).")).toBeVisible();
  await page.getByRole('link', { name: 'All places' }).click();
  await expect(page.getByRole('region', { name: 'Map' })).toBeVisible();
});

test('the app can be installed', async ({ page, request, browserName }) => {
  test.skip(browserName !== 'chromium', 'Only Chromium tells what it makes of the manifest.');
  await page.goto('/');
  const session = await page.context().newCDPSession(page);
  const { errors, data } = await session.send('Page.getAppManifest');
  expect(errors).toEqual([]);
  const manifest = JSON.parse(data ?? '{}') as { display: string; icons: { src: string; type: string }[] };
  expect(manifest.display).toBe('standalone');
  for (const icon of [...manifest.icons, { src: '/icon-180.png', type: 'image/png' }]) {
    // A missing file would answer with the app's page, so the status alone proves nothing.
    expect((await request.get(icon.src)).headers()['content-type'], icon.src).toContain(icon.type);
  }
  const { installabilityErrors } = await session.send('Page.getInstallabilityErrors');
  expect(installabilityErrors.map((error) => error.errorId).filter((id) => id !== 'in-incognito')).toEqual([]);
});
