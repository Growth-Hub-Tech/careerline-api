import { render, screen, within } from '@testing-library/react';
import { App } from './App';
import { PAGES } from './pages';
import webNetlifyToml from '../../web/netlify.toml?raw';

// The website's netlify.toml proxies these paths here: a page missing there is unreachable, and a
// path there with no page shows the landing site's 404
const proxiedPaths = () =>
  [
    ...webNetlifyToml.matchAll(
      /from = "([^"*]+)"\s+to = "https:\/\/careerline-landing\.netlify\.app/g,
    ),
  ].map((match) => match[1]);

describe('landing pages', () => {
  it('are exactly the paths the website proxies here', () => {
    expect(proxiedPaths().sort()).toEqual(PAGES.map((page) => page.path).sort());
  });

  it('redirect signed-in visitors only from the marketing pages', () => {
    const marketing = PAGES.filter((page) => page.marketing).map((page) => page.path);
    expect(marketing.sort()).toEqual(
      ['/', '/for-individuals', '/for-organizations', '/for-recruiters', '/how-it-works'].sort(),
    );
  });

  it.each(PAGES.map((page) => [page.path, page] as const))(
    '%s renders with the site header, one heading and the footer',
    (_path, page) => {
      render(<App page={page} />);

      expect(screen.getByRole('navigation', { name: 'Main' })).toBeInTheDocument();
      expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1);
      expect(
        within(screen.getByRole('contentinfo')).getByRole('link', { name: 'Terms' }),
      ).toHaveAttribute('href', '/terms');
    },
  );
});
