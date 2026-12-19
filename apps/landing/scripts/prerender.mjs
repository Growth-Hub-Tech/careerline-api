/* global console, process */
// Writes one static HTML file per landing page from the client build's template and the server
// build's render(), under dist/_landing/pages/ (index.html, help.html, ...). The app's site serves
// them on its own address (apps/web/netlify.toml proxies /help to /_landing/pages/help), so the
// signed-in check sees the app's browser storage. Netlify serves /help from help.html.
//
// For one release the pages are also written at the root (dist/index.html, dist/help.html), so
// the previous app release, which redirects visitors here, keeps working while both sites deploy.
// Then the root copies go and this site redirects every visitor to the app's address.
import { mkdir, readFile, readdir, rm, writeFile } from 'node:fs/promises';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const root = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const dist = join(root, 'dist');
const assets = join(dist, '_landing');

// The address the pages are served on (the app's), for canonical links
const site = (process.env.VITE_SITE_URL ?? 'https://app-careerline.netlify.app').replace(/\/$/, '');
// Netlify deploy previews (CONTEXT is set by Netlify) are never indexed
const noindex = Boolean(process.env.CONTEXT) && process.env.CONTEXT !== 'production';

const escape = (text) =>
  text.replace(/&/g, '&amp;').replace(/</g, '&lt;').replace(/>/g, '&gt;').replace(/"/g, '&quot;');

const template = await readFile(join(assets, 'index.html'), 'utf8');
const server = await import(pathToFileURL(join(root, 'dist-server', 'entry-server.js')).href);

// Pages from an earlier build go; this build's assets in dist/_landing stay
for (const entry of await readdir(dist)) {
  if (entry !== '_landing') await rm(join(dist, entry), { recursive: true, force: true });
}
await writeFile(join(assets, 'signed-in.js'), server.SIGNED_IN_SCRIPT);

for (const page of server.PAGES) {
  const head = [
    `<title>${escape(page.title)}</title>`,
    `<meta name="description" content="${escape(page.description)}" />`,
    `<link rel="canonical" href="${site}${page.path}" />`,
    ...(noindex ? ['<meta name="robots" content="noindex" />'] : []),
    ...(page.marketing ? ['<script src="/_landing/signed-in.js"></script>'] : []),
  ].join('\n    ');
  const html = template
    .replace('<!--head-->', head)
    .replace('<!--app-->', server.render(page.path));
  const name = page.path === '/' ? 'index.html' : `${page.path.slice(1)}.html`;
  for (const file of [join(assets, 'pages', name), join(dist, name)]) {
    await mkdir(dirname(file), { recursive: true });
    await writeFile(file, html);
  }
  console.log(`prerendered ${page.path}`);
}

await rm(join(assets, 'index.html'));
