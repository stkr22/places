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

test('a collection holds others and covers their places', async ({ page, api, tag }) => {
  const [kyoto, osaka] = [await api.place({ name: `Tempel ${tag}` }), await api.place({ name: `Burg ${tag}` })];
  const headers = { 'X-Requested-With': 'places' };
  const ids: string[] = [];
  for (const [name, places] of [['Japan', []], ['Kyoto', [kyoto.id]], ['Osaka', [osaka.id]]] as const) {
    const { id } = await api.post<{ id: string }>('/collections', { name: `${name} ${tag}` });
    await page.request.put(`/api/v1/collections/${id}/places`, { data: { place_ids: places }, headers });
    ids.push(id);
  }
  await page.request.patch(`/api/v1/collections/${ids[1]}`, { data: { parent_id: ids[0] }, headers });

  await page.goto(`/collections/${ids[2]}`);
  await page.getByRole('button', { name: 'Edit collection' }).click();
  await page.getByLabel('Part of').selectOption({ label: `Japan ${tag}` });
  await page.getByRole('button', { name: 'Save changes' }).click();
  await page.getByRole('link', { name: `Japan ${tag}` }).click();
  const inside = page.getByRole('list', { name: `Collections in Japan ${tag}` });
  await expect(inside.getByRole('listitem')).toContainText([`Kyoto ${tag}`, `Osaka ${tag}`]);
  await page.getByRole('link', { name: 'Show on map' }).click();
  await expect(page.getByRole('heading', { name: '2 places' })).toBeVisible();

  await page.goto('/collections');
  await expect(page.getByRole('link', { name: `Japan ${tag}` })).toContainText('2 collections, 2 places');
  await expect(page.getByRole('link', { name: `Kyoto ${tag}` })).toBeHidden();
});

test('one tap adds a place to a suggested collection and removes it', async ({ page, api, tag }) => {
  // Far from the places of other tests, whose collections would be suggested too.
  const [first, second] = [await api.place({ name: `Eins ${tag}`, lat: -40, lon: 60 }), await api.place({ name: `Zwei ${tag}`, lat: -40, lon: 60 })];
  const { id } = await api.post<{ id: string }>('/collections', { name: `Nah ${tag}` });
  await page.request.put(`/api/v1/collections/${id}/places/${first.id}`, { headers: { 'X-Requested-With': 'places' } });
  await page.goto(`/places/${second.id}`);
  await page.getByRole('button', { name: `Add to Nah ${tag}` }).click();
  await expect(page.getByRole('link', { name: `Nah ${tag}` })).toBeVisible();
  await page.getByRole('button', { name: `Remove from Nah ${tag}` }).click();
  await expect(page.getByRole('button', { name: `Add to Nah ${tag}` })).toBeVisible();
});
