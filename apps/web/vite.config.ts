import { appendFileSync, readFileSync } from 'node:fs';
import { resolve } from 'node:path';
import { loadEnv, type Plugin } from 'vite';
import { defineConfig } from 'vitest/config';
import react from '@vitejs/plugin-react';
import tailwindcss from '@tailwindcss/vite';

// The origin of a full http(s) address, or a build error that says what is wrong
const originOf = (name: string, value: string | undefined) => {
  try {
    const url = new URL(value ?? '');
    if (url.protocol === 'https:' || url.protocol === 'http:') return url.origin;
  } catch {
    // reported below
  }
  throw new Error(
    `${name} must be a full address such as https://api.example.com/api/v1 (got "${value ?? ''}"). ` +
      'Set it in the environment or in .env.<mode>.',
  );
};

// Netlify reads dist/_headers. The Content-Security-Policy is written there at build time, so
// connect-src names exactly the API (and error monitoring) this build talks to.
const securityHeaders = (connectTo: readonly string[], noindex: boolean): Plugin => {
  let headersFile = '';

  return {
    name: 'careerline:security-headers',
    apply: 'build',
    configResolved(config) {
      headersFile = resolve(config.root, config.build.outDir, '_headers');
    },
    transformIndexHtml() {
      return noindex
        ? [{ tag: 'meta', attrs: { name: 'robots', content: 'noindex' }, injectTo: 'head' }]
        : [];
    },
    writeBundle() {
      const policy = [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self' 'unsafe-inline' https://fonts.googleapis.com https://api.fontshare.com",
        "font-src 'self' https://fonts.gstatic.com https://cdn.fontshare.com",
        "img-src 'self' data: blob:",
        `connect-src 'self' ${connectTo.join(' ')}`,
        "frame-ancestors 'none'",
        "base-uri 'self'",
        "form-action 'self'",
        "object-src 'none'",
      ].join('; ');
      const lines = ['/*', `  Content-Security-Policy: ${policy}`];
      if (noindex) lines.push('  X-Robots-Tag: noindex');
      appendFileSync(headersFile, `\n${lines.join('\n')}\n`);
    },
  };
};

// The landing pages' paths, read from the redirects in netlify.toml (the one list of them)
const landingPaths = () =>
  [
    ...readFileSync(resolve(import.meta.dirname, 'netlify.toml'), 'utf8').matchAll(
      /from = "([^"*]+)"\s+to = "https:\/\/career-line\.netlify\.app/g,
    ),
  ].map((match) => match[1]);

// In development the landing pages come from the landing dev server (apps/landing, port 5174),
// as if on one site (in production they are their own site). Its files live under /_landing/.
const landingDevProxy = (target = process.env.LANDING_DEV_URL ?? 'http://localhost:5174') => {
  const exact = landingPaths().map((path) => path.replace(/[.*+?^${}()|[\]\\]/g, '\\$&'));
  return {
    [`^(${exact.join('|')})(\\?.*)?$`]: { target, rewrite: (path: string) => `/_landing${path}` },
    '/_landing': { target, ws: true },
  };
};

export default defineConfig(({ command, mode }) => {
  const plugins = [react(), tailwindcss()];

  // Netlify deploy previews and branch deploys (CONTEXT is set by Netlify) call the API through
  // their own /api proxy, so the sign-in cookie stays on their address. They are never indexed.
  const netlifyContext = process.env.CONTEXT;
  const isNetlifyPreview = Boolean(netlifyContext) && netlifyContext !== 'production';
  if (command === 'build' && isNetlifyPreview && process.env.DEPLOY_PRIME_URL) {
    process.env.VITE_API_URL = `${process.env.DEPLOY_PRIME_URL}/api/v1`;
  }

  // A build without the API address would call the website's own host instead: refuse it
  if (command === 'build') {
    const env = loadEnv(mode, process.cwd(), 'VITE_');
    const connectTo = [originOf('VITE_API_URL', env.VITE_API_URL)];
    if (env.VITE_SENTRY_DSN) connectTo.push(originOf('VITE_SENTRY_DSN', env.VITE_SENTRY_DSN));
    plugins.push(securityHeaders(connectTo, isNetlifyPreview));
  }

  return {
    plugins,
    server: { proxy: landingDevProxy() },
    build: {
      rollupOptions: {
        output: {
          manualChunks: {
            react: ['react', 'react-dom', 'react-router-dom'],
            forms: ['react-hook-form', '@hookform/resolvers', 'zod'],
            data: ['@tanstack/react-query', 'zustand'],
            monitoring: ['@sentry/react'],
          },
        },
      },
    },
    test: {
      environment: 'jsdom',
      globals: true,
      setupFiles: ['./src/test/setup.ts'],
      css: false,
      maxWorkers: 4,
    },
  };
});
