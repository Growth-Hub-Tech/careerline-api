import { isValidElement, type ReactNode } from 'react';
import { render, screen } from '@testing-library/react';
import { createMemoryRouter, RouterProvider, type RouteObject } from 'react-router-dom';
import { USER_TYPES, useUserStore, type User, type UserType } from '../lib/user';
import { getRoutes } from '.';
import { PAGE_ACCESS, PUBLIC_PATHS, SIGNED_OUT_PATHS } from './access';
import { RedirectSignedIn } from './guards/RedirectSignedIn';
import { RequireAccess } from './guards/RequireAccess';

type Area = 'public' | 'signed-out' | 'signed-in';

interface Page {
  readonly path: string;
  readonly area: Area;
  readonly allow: readonly UserType[];
}

// Every page in the route tree, with the guards above it
const pagesOf = (
  routes: readonly RouteObject[],
  area: Area = 'public',
  allow: readonly UserType[] = USER_TYPES,
): Page[] =>
  routes.flatMap((route) => {
    const element: ReactNode = route.element;
    let nextArea = area;
    let nextAllow = allow;
    if (isValidElement<{ allow?: readonly UserType[] }>(element)) {
      if (element.type === RedirectSignedIn) nextArea = 'signed-out';
      if (element.type === RequireAccess) {
        nextArea = 'signed-in';
        nextAllow = element.props.allow ?? allow;
      }
    }
    const own = route.path ? [{ path: route.path, area: nextArea, allow: nextAllow }] : [];
    return [...own, ...pagesOf(route.children ?? [], nextArea, nextAllow)];
  });

const PAGES = pagesOf(getRoutes());

describe('route areas', () => {
  it('puts every page in exactly one area, as routes/access.ts lists it', () => {
    const areaOf = (path: string): Area | undefined =>
      PUBLIC_PATHS.includes(path)
        ? 'public'
        : SIGNED_OUT_PATHS.includes(path)
          ? 'signed-out'
          : path in PAGE_ACCESS
            ? 'signed-in'
            : undefined;
    for (const page of PAGES) {
      expect({ path: page.path, area: areaOf(page.path) }).toEqual({
        path: page.path,
        area: page.area,
      });
    }
  });

  it.each(PAGES.filter((page) => page.area === 'signed-in').map((page) => [page.path, page]))(
    '%s is open to exactly the user types PAGE_ACCESS lists',
    (path, page) => {
      expect([...page.allow].sort()).toEqual([...(PAGE_ACCESS[path] ?? [])].sort());
    },
  );

  it('lists no page that is not in the route tree', () => {
    const paths = new Set(PAGES.map((page) => page.path));
    expect(
      [...Object.keys(PAGE_ACCESS), ...PUBLIC_PATHS, ...SIGNED_OUT_PATHS].filter(
        (path) => !paths.has(path),
      ),
    ).toEqual([]);
  });

  it('keeps individual pages from organisation members and organisation pages from individuals', () => {
    const individual = [
      '/tests',
      '/tests/:testId',
      '/reports',
      '/assessment',
      '/programmes/:programmeId',
    ];
    const organisation = ['/candidates', '/team', '/users', '/assessments', '/assessments/new'];
    for (const path of individual) {
      expect(PAGE_ACCESS[path]?.some((t) => t === 'recruiter' || t === 'organization')).toBe(false);
    }
    for (const path of organisation) {
      expect(PAGE_ACCESS[path]?.some((t) => t === 'beginner' || t === 'self-test')).toBe(false);
    }
  });
});

const ada = (userType: UserType): User => ({ name: 'Ada', email: 'ada@example.com', userType });

const show = (text: string) => <p>{text}</p>;

const renderAt = (entry: string | { pathname: string; state: unknown }) =>
  render(
    <RouterProvider
      router={createMemoryRouter(
        [
          {
            element: <RedirectSignedIn />,
            children: [{ path: '/sign-in', element: show('Sign in') }],
          },
          {
            element: <RequireAccess />,
            children: [
              { path: '/dashboard', element: show('Dashboard') },
              { path: '/get-started', element: show('Get started') },
              {
                element: <RequireAccess allow={['organization']} />,
                children: [{ path: '/team', element: show('Team') }],
              },
              {
                element: <RequireAccess allow={['self-test']} />,
                children: [{ path: '/tests', element: show('Tests') }],
              },
            ],
          },
          { path: '/no-access', element: show('No access') },
        ],
        { initialEntries: [entry] },
      )}
    />,
  );

describe('guards', () => {
  afterEach(() => useUserStore.setState({ user: null, roles: {} }));

  it('sends a signed-out visitor to sign in', () => {
    renderAt('/dashboard');
    expect(screen.getByText('Sign in')).toBeInTheDocument();
  });

  it('sends a signed-in user from sign-in to their dashboard', () => {
    useUserStore.setState({ user: ada('self-test'), roles: { 'ada@example.com': 'self-test' } });
    renderAt('/sign-in');
    expect(screen.getByText('Dashboard')).toBeInTheDocument();
  });

  it('sends a signed-in user back to the page that asked them to sign in', () => {
    useUserStore.setState({ user: ada('self-test'), roles: { 'ada@example.com': 'self-test' } });
    renderAt({ pathname: '/sign-in', state: { from: { pathname: '/tests' } } });
    expect(screen.getByText('Tests')).toBeInTheDocument();
  });

  it('never follows a "from" that leaves the site', () => {
    useUserStore.setState({ user: ada('self-test'), roles: { 'ada@example.com': 'self-test' } });
    renderAt({ pathname: '/sign-in', state: { from: { pathname: '//evil.example' } } });
    expect(screen.getByText('Dashboard')).toBeInTheDocument();
  });

  it('sends an individual who has not chosen a type from sign-in to Get started', () => {
    useUserStore.setState({ user: ada('beginner'), roles: {} });
    renderAt('/sign-in');
    expect(screen.getByText('Get started')).toBeInTheDocument();
  });

  it('treats a recruiter choice made by an individual as no choice', () => {
    useUserStore.setState({ user: ada('beginner'), roles: { 'ada@example.com': 'recruiter' } });
    renderAt('/sign-in');
    expect(screen.getByText('Get started')).toBeInTheDocument();
  });

  it('keeps an individual out of organisation pages', () => {
    useUserStore.setState({ user: ada('self-test'), roles: { 'ada@example.com': 'self-test' } });
    renderAt('/team');
    expect(screen.getByText('No access')).toBeInTheDocument();
  });

  it('keeps an organisation member out of individual pages', () => {
    useUserStore.setState({ user: ada('organization') });
    renderAt('/tests');
    expect(screen.getByText('No access')).toBeInTheDocument();
  });
});
