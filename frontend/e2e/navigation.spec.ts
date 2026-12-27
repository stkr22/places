import { expect, test } from '@playwright/test';

test('home page renders for the signed-in user', async ({ page }) => {
  await page.goto('/');
  await expect(page.getByRole('heading', { name: 'Places', level: 1 })).toBeVisible();
  await expect(page.getByText('Demo User')).toBeVisible();
});

test('unknown routes explain themselves', async ({ page }) => {
  await page.goto('/no-such-page');
  await expect(page.getByText("This page doesn't exist.")).toBeVisible();
  await page.getByRole('link', { name: 'Back to home' }).click();
  await expect(page.getByRole('heading', { name: 'Places', level: 1 })).toBeVisible();
});
