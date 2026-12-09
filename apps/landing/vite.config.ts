import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'vitest/config';

// Every landing file is served under /_landing/: the website's address proxies that path (and the
// landing pages themselves) to this site, so landing files never collide with the website's.
// scripts/prerender.mjs writes one HTML file per page into dist/.
export default defineConfig({
  base: '/_landing/',
  plugins: [react(), tailwindcss()],
  server: { port: 5174, strictPort: true },
  build: { outDir: 'dist/_landing', emptyOutDir: true },
  test: {
    environment: 'jsdom',
    globals: true,
    setupFiles: ['./src/test/setup.ts'],
    css: false,
  },
});
