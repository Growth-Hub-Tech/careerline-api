import { StrictMode } from 'react';
import { createRoot, hydrateRoot } from 'react-dom/client';
import './styles.css';
import { App } from './App';
import { PAGES, SIGNED_IN_HOME, pageFor } from './pages';
import { isSignedIn } from './signedIn';

// On the website's address the path is the page's (/help). Opened directly in development it
// starts with the base (/_landing/help).
const path = window.location.pathname.replace(/^\/_landing/, '').replace(/(.)\/$/, '$1') || '/';
const page = pageFor(path) ?? PAGES[0];
const root = document.getElementById('root');

// The prerendered pages redirect from <head> already; this covers development
if (page && page.marketing && isSignedIn(window.localStorage)) {
  window.location.replace(SIGNED_IN_HOME);
} else if (page && root) {
  document.title = page.title;
  const app = (
    <StrictMode>
      <App page={page} />
    </StrictMode>
  );
  if (root.firstElementChild) hydrateRoot(root, app);
  else createRoot(root).render(app);
}
