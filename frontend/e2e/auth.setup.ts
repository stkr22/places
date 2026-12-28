import { expect, test as setup } from '@playwright/test';

// Authenticate once via the dev-login bypass and persist the session cookie so
// every test starts logged in. This stands in for the OIDC flow, which can't
// run without a live Zitadel.
setup('authenticate via dev-login', async ({ page }) => {
  await page.goto('/auth/dev-login');
  await expect(page.getByRole('navigation', { name: 'Main' })).toBeVisible();
  await page.context().storageState({ path: 'e2e/.auth/state.json' });
});
