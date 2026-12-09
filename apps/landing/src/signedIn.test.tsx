import { USER_STORAGE_KEY } from '@careerline/shared';
import { render, screen } from '@testing-library/react';
import { App } from './App';
import { pageFor } from './pages';
import { isSignedIn, signedInRedirectScript } from './signedIn';

const remember = (user: unknown) =>
  window.localStorage.setItem(USER_STORAGE_KEY, JSON.stringify({ state: { user }, version: 0 }));

afterEach(() => window.localStorage.clear());

describe('isSignedIn', () => {
  it('reads the user the website remembers', () => {
    expect(isSignedIn(window.localStorage)).toBe(false);
    remember(null);
    expect(isSignedIn(window.localStorage)).toBe(false);
    remember({ name: 'Ada', email: 'ada@example.com', userType: 'self-test' });
    expect(isSignedIn(window.localStorage)).toBe(true);
  });

  it('treats unreadable storage as signed out', () => {
    window.localStorage.setItem(USER_STORAGE_KEY, '{not json');
    expect(isSignedIn(window.localStorage)).toBe(false);
  });
});

describe('signedInRedirectScript', () => {
  const run = () => {
    const replace = vi.fn();
    // The script runs as written into the page, with location stubbed
    new Function('location', signedInRedirectScript('/dashboard'))({ replace });
    return replace;
  };

  it('sends a signed-in visitor to the dashboard', () => {
    remember({ name: 'Ada' });
    expect(run()).toHaveBeenCalledWith('/dashboard');
  });

  it('leaves visitors and signed-out browsers on the page', () => {
    expect(run()).not.toHaveBeenCalled();
    remember(null);
    expect(run()).not.toHaveBeenCalled();
    window.localStorage.setItem(USER_STORAGE_KEY, '{not json');
    expect(run()).not.toHaveBeenCalled();
  });
});

describe('the header on a help page', () => {
  it('offers the dashboard to someone signed in', () => {
    remember({ name: 'Ada' });
    const page = pageFor('/help');
    if (!page) throw new Error('no help page');
    render(<App page={page} />);

    expect(screen.getByRole('link', { name: 'Go to dashboard' })).toHaveAttribute(
      'href',
      '/dashboard',
    );
  });
});
