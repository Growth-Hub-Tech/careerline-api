import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClientProvider } from '@tanstack/react-query';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { queryClient } from './lib/queryClient';
import { routes } from './routes';
import { fakeApi } from './test/server';

const ADMIN = { email: 'ops@example.com', role: 'superadmin', last_login_at: null };
const FLAG = {
  key: 'assessment_builder',
  enabled: false,
  organisation_ids: [12],
  description: 'The builder',
  updated_at: '2026-12-09T10:00:00Z',
};

const open = (path: string) =>
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={createMemoryRouter(routes, { initialEntries: [path] })} />
    </QueryClientProvider>,
  );

afterEach(() => {
  queryClient.clear();
  vi.unstubAllGlobals();
});

describe('the admin app', () => {
  it('sends a visitor who isn’t signed in to the sign-in page', async () => {
    fakeApi({
      'GET /admin/me': () => ({ status: 401, error: { code: 'unauthorized', message: 'x' } }),
    });
    open('/audit-log');

    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
  });

  it('asks for a new password after a sign-in with the temporary one, then opens the app', async () => {
    let signedIn = false;
    let changed = false;
    const calls = fakeApi({
      'GET /admin/me': () =>
        signedIn
          ? { data: { ...ADMIN, must_change_password: !changed } }
          : { status: 401, error: { code: 'unauthorized', message: 'x' } },
      'POST /admin/auth/login': () => {
        signedIn = true;
        return { data: { ...ADMIN, must_change_password: true } };
      },
      'POST /admin/me/password': () => {
        changed = true;
        return { data: { ...ADMIN, must_change_password: false } };
      },
      'GET /admin/feature-flags': () => ({ data: [FLAG] }),
    });
    open('/');

    await userEvent.type(await screen.findByLabelText('Email'), 'ops@example.com');
    await userEvent.type(screen.getByLabelText('Password'), 'temporary-pass');
    await userEvent.click(screen.getByRole('button', { name: 'Sign in' }));

    expect(
      await screen.findByRole('heading', { name: 'Choose your password' }),
    ).toBeInTheDocument();
    await userEvent.type(screen.getByLabelText('Current password'), 'temporary-pass');
    await userEvent.type(screen.getByLabelText('New password'), 'a long and unusual phrase');
    await userEvent.type(
      screen.getByLabelText('Repeat the new password'),
      'a long and unusual phrase',
    );
    await userEvent.click(screen.getByRole('button', { name: 'Save password' }));

    expect(await screen.findByRole('heading', { name: 'Feature flags' })).toBeInTheDocument();
    expect(calls.find((call) => call.path === '/admin/me/password')?.body).toEqual({
      current_password: 'temporary-pass',
      new_password: 'a long and unusual phrase',
    });
  });

  it('shows the API’s reason when the new password is refused', async () => {
    fakeApi({
      'GET /admin/me': () => ({ data: { ...ADMIN, must_change_password: true } }),
      'POST /admin/me/password': () => ({
        status: 400,
        error: { code: 'weak_password', message: 'Choose a password that is harder to guess' },
      }),
    });
    open('/feature-flags');

    await userEvent.type(await screen.findByLabelText('Current password'), 'temporary-pass');
    await userEvent.type(screen.getByLabelText('New password'), 'password1234');
    await userEvent.type(screen.getByLabelText('Repeat the new password'), 'password1234');
    await userEvent.click(screen.getByRole('button', { name: 'Save password' }));

    expect(
      await screen.findByText('Choose a password that is harder to guess'),
    ).toBeInTheDocument();
  });

  it('turns a flag on for everyone', async () => {
    let flag = FLAG;
    const calls = fakeApi({
      'GET /admin/me': () => ({ data: { ...ADMIN, must_change_password: false } }),
      'GET /admin/feature-flags': () => ({ data: [flag] }),
      'PUT /admin/feature-flags/assessment_builder': (body) => {
        flag = { ...flag, ...(body as object) };
        return { data: flag };
      },
    });
    open('/feature-flags');

    const table = await screen.findByRole('table', { name: 'Feature flags' });
    expect(within(table).getByText('On for 1 organisation')).toBeInTheDocument();
    await userEvent.click(within(table).getByRole('button', { name: 'Change assessment_builder' }));
    await userEvent.click(screen.getByLabelText('On for everyone'));
    await userEvent.click(screen.getByRole('button', { name: 'Save flag' }));

    expect(
      await screen.findByText('On for everyone', { selector: 'span *, span' }),
    ).toBeInTheDocument();
    expect(calls.find((call) => call.method === 'PUT')?.body).toEqual({
      enabled: true,
      organisation_ids: [12],
      description: 'The builder',
    });
  });

  it('signs out', async () => {
    let signedIn = true;
    fakeApi({
      'GET /admin/me': () =>
        signedIn
          ? { data: { ...ADMIN, must_change_password: false } }
          : { status: 401, error: { code: 'unauthorized', message: 'x' } },
      'GET /admin/feature-flags': () => ({ data: [] }),
      'POST /admin/auth/logout': () => {
        signedIn = false;
        return { data: { status: 'accepted' } };
      },
    });
    open('/feature-flags');

    await userEvent.click(await screen.findByRole('button', { name: 'Sign out' }));
    expect(await screen.findByRole('heading', { name: 'Sign in' })).toBeInTheDocument();
  });
});
