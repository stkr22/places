import { test as base, expect } from '@playwright/test';
import type { APIResponse, Page } from '@playwright/test';

export { expect };

interface NewPlace {
  name: string;
  lat?: number;
  lon?: number;
  category?: string;
  address?: string;
  notes?: string;
  tags?: string[];
}

interface Place {
  id: string;
  name: string;
}

/** Sets up data through the API, so a test only clicks through what it is about. */
class Api {
  constructor(private readonly page: Page) {}

  async post<T>(path: string, data: unknown): Promise<T> {
    return this.read<T>(await this.page.request.post(`/api/v1${path}`, { data, headers: { 'X-Requested-With': 'places' } }));
  }

  async get<T>(path: string): Promise<T> {
    return this.read<T>(await this.page.request.get(`/api/v1${path}`));
  }

  async place({ category = 'Restaurant', ...place }: NewPlace): Promise<Place> {
    const categories = await this.get<{ id: string; name: string }[]>('/categories');
    const category_id = categories.find(({ name }) => name === category)?.id;
    return this.post('/places', { lat: 52.5522, lon: 13.3939, ...place, category_id });
  }

  private async read<T>(response: APIResponse): Promise<T> {
    expect(response.ok(), `${response.url()}: ${response.status()} ${await response.text()}`).toBe(true);
    return (await response.json()) as T;
  }
}

export const test = base.extend<{ api: Api; tag: string }>({
  page: async ({ page }, use) => {
    // The app then draws its pins on a plain background; no test may need the internet.
    await page.route('https://tiles.openfreemap.org/**', (route) => route.abort());
    await page.route('**/api/v1/lookup/area?*', (route) => route.fulfill({ json: null }));
    await use(page);
  },
  api: async ({ page }, use) => use(new Api(page)),
  // A word that only this test's places contain, to find them among those of other tests.
  // eslint-disable-next-line no-empty-pattern
  tag: async ({}, use, info) => use(`t${info.testId.replace(/[^a-z0-9]/g, '').slice(-8)}${info.project.name}${info.retry}`),
});
