import { defineConfig, devices } from '@playwright/test';

import { WORKER_TOKEN } from './e2e/worker';

// End-to-end tests drive the real SPA against a real backend. Playwright starts
// both servers itself: an isolated backend on a throwaway SQLite file with the
// dev-login bypass enabled (no Zitadel needed), and Vite serving the built
// app, which proxies /api and /auth to it. Auth runs once in a setup project and is reused
// via storageState.

// Not the ports of `npm run dev`: these tests write, and must never end up in
// the database of a dev server that happens to be running.
const BACKEND = 'http://127.0.0.1:8010';
const FRONTEND = 'http://localhost:5183';

// A dev container forwards the desktop's display. Chromium then tries to draw on
// it even when headless, finds no WebGL there, and the map stays empty.
const env = Object.fromEntries(
  Object.entries(process.env).filter(([name, value]) => value !== undefined && !['DISPLAY', 'WAYLAND_DISPLAY'].includes(name)),
) as Record<string, string>;

export default defineConfig({
  testDir: './e2e',
  // All tests share one database, so each works on places of its own.
  fullyParallel: true,
  workers: process.env.CI ? 2 : 4,
  forbidOnly: !!process.env.CI,
  retries: process.env.CI ? 1 : 0,
  reporter: 'list',
  use: {
    baseURL: FRONTEND,
    trace: 'on-first-retry',
    locale: 'en-GB',
    timezoneId: 'Europe/Berlin',
    geolocation: { latitude: 52.5522, longitude: 13.3939 },
    permissions: ['geolocation', 'clipboard-read', 'clipboard-write'],
    launchOptions: { env },
  },
  projects: [
    { name: 'setup', testMatch: /.*\.setup\.ts/ },
    {
      name: 'desktop',
      use: { ...devices['Desktop Chrome'], storageState: 'e2e/.auth/state.json' },
      dependencies: ['setup'],
    },
    {
      name: 'phone',
      use: { ...devices['Pixel 7'], storageState: 'e2e/.auth/state.json' },
      dependencies: ['setup'],
    },
  ],
  webServer: [
    {
      // Run from the repo root; recreate a clean DB and migrate before serving.
      command:
        'uv run sh -c "rm -rf places-e2e.db places-e2e.db-wal places-e2e.db-shm photos-e2e && alembic upgrade head && uvicorn places.main:app --host 127.0.0.1 --port 8010"',
      cwd: '..',
      url: `${BACKEND}/healthz`,
      reuseExistingServer: false,
      timeout: 120_000,
      env: {
        SESSION_SECRET_KEY: 'e2e-test-secret-key-0123456789abcdef',
        SESSION_COOKIE_SECURE: 'false',
        PLACES_WORKER_TOKEN: WORKER_TOKEN,
        DATABASE_URL: 'sqlite+aiosqlite:///./places-e2e.db',
        PHOTO_DIR: 'photos-e2e',
        // Nothing answers there: no test may ask the public servers.
        BORDERS_URL: 'http://127.0.0.1:9',
        DEV_AUTH_BYPASS: 'true',
        FRONTEND_URL: FRONTEND,
        // Nothing listens there: tests must not depend on, or bother, the public service.
        GEOCODER_URL: 'http://127.0.0.1:9',
        TRAVEL_TIME_URL: '',
        // Ignore a developer's .env: its real OIDC settings must not
        // leak into this isolated backend.
        PLACES_ENV_FILE: '',
      },
    },
    {
      // The production build, as deployed. It also runs next to `npm run dev`, which
      // allows only one dev server per project.
      command: 'npm run build && npx vite preview --host localhost --port 5183 --strictPort',
      url: FRONTEND,
      reuseExistingServer: false,
      timeout: 120_000,
      env: { DEV_BACKEND_URL: BACKEND },
    },
  ],
});
