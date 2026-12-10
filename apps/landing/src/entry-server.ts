// Used only at build time by scripts/prerender.mjs (vite build --ssr)
import { createElement } from 'react';
import { renderToString } from 'react-dom/server';
import { App } from './App';
import { PAGES, SIGNED_IN_HOME, pageFor } from './pages';
import { signedInRedirectScript } from './signedIn';

export { PAGES };

export const SIGNED_IN_SCRIPT = signedInRedirectScript(SIGNED_IN_HOME);

export const render = (path: string) => {
  const page = pageFor(path);
  if (!page) throw new Error(`No landing page at ${path}`);
  return renderToString(createElement(App, { page }));
};
