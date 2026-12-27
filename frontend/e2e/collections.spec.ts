import { expect, test } from './fixtures';

test('group places, order them and see them on the map', async ({ page, api, tag }) => {
  const names = [`Alpha ${tag}`, `Beta ${tag}`];
  const [first] = [await api.place({ name: names[0] }), await api.place({ name: names[1] })];
  await page.goto(`/places/${first.id}`);
  await page.getByRole('button', { name: 'Add to a collection' }).click();
  await page.getByLabel('Name of a new collection').fill(`Trip ${tag}`);
  await page.getByRole('button', { name: 'Create' }).click();
  await expect(page.getByRole('checkbox', { name: new RegExp(`Trip ${tag}`) })).toBeChecked();

  await page.goto(`/?q=Beta ${tag}`);
  await page.getByRole('link', { name: new RegExp(names[1]) }).click();
  await page.getByRole('button', { name: 'Add to a collection' }).click();
  await page.getByRole('checkbox', { name: new RegExp(`Trip ${tag}`) }).click();
  await expect(page.getByRole('checkbox', { name: new RegExp(`Trip ${tag}`) })).toBeChecked();

  await page.goto('/collections');
  await page.getByRole('link', { name: new RegExp(`Trip ${tag}`) }).click();
  const entries = page.getByRole('list', { name: 'Places in order' }).getByRole('listitem');
  await expect(entries).toContainText(names);

  await page.getByRole('button', { name: `Move ${names[0]}`, exact: true }).focus();
  const saved = page.waitForResponse((response) => response.request().method() === 'PUT' && response.url().includes('/collections/'));
  await page.keyboard.press('Space');
  await page.waitForTimeout(300);
  await page.keyboard.press('ArrowDown');
  await page.waitForTimeout(300);
  await page.keyboard.press('Space');
  await saved;
  await page.reload();
  await expect(entries).toContainText([names[1], names[0]]);

  await page.getByRole('link', { name: 'Show on map' }).click();
  await expect(page.getByRole('heading', { name: '2 places' })).toBeVisible();
});
