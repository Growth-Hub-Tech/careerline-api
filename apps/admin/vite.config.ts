import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'vitest/config';

// The admin app always calls the API on its own address (/api/v1): Netlify proxies /api to the
// server in production, and this dev server proxies it to a local API. The admin cookie is
// host-only, so it never leaves the admin site's address.
export default defineConfig({
  plugins: [react(), tailwindcss()],
  server: {
    port: 5175,
    strictPort: true,
    proxy: { '/api': process.env.ADMIN_API_PROXY ?? 'http://localhost:8000' },
  },
  preview: {
    port: 5175,
    strictPort: true,
    proxy: { '/api': process.env.ADMIN_API_PROXY ?? 'http://localhost:8000' },
  },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    css: false,
  },
});
