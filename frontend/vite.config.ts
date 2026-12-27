import babel from '@rolldown/plugin-babel';
import tailwindcss from '@tailwindcss/vite';
import react, { reactCompilerPreset } from '@vitejs/plugin-react';
import { defineConfig } from 'vite';

// In local dev the backend runs on :8000; proxying /api and /auth mirrors the
// production routing so cookies stay first-party in both setups.
export default defineConfig({
  plugins: [
    react(),
    // React Compiler memoizes components and hooks automatically, so the code
    // doesn't hand-maintain useMemo/useCallback dependency lists.
    babel({ presets: [reactCompilerPreset()] }),
    tailwindcss(),
  ],
  server: {
    host: true,
    port: 5173,
    proxy: {
      '/api': { target: process.env.DEV_BACKEND_URL ?? 'http://localhost:8000', changeOrigin: true },
      '/auth': { target: process.env.DEV_BACKEND_URL ?? 'http://localhost:8000', changeOrigin: true },
    },
  },
});
