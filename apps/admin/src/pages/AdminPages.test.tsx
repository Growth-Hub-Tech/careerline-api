import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClientProvider } from '@tanstack/react-query';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { queryClient } from '../lib/queryClient';
import { routes } from '../routes';
import { fakeApi } from '../test/server';

const ADMIN = {
  email: 'ops@example.com',
  role: 'superadmin',
  last_login_at: null,
  must_change_password: false,
};
const point = (day: string, value: number) => ({ day, value });
const DASHBOARD = {
  since: '2026-12-01',
  until: '2026-12-02',
  totals: {
    individuals: 12,
    organisations: 3,
    organisation_members: 7,
    signups: 4,
    assessments_created: 2,
    attempts_started: 9,
    attempts_completed: 6,
    ai_requests: 20,
    ai_failed_requests: 1,
    ai_tokens: 5000,
    ai_cost_usd: '0.42',
    ai_remaining_this_month_usd: null,
    revenue: { amount: 1_500_000, currency: 'NGN' },
    payments_succeeded: 3,
    payments_failed: 1,
    active_subscriptions: 2,
  },
  series: {
    signups: [point('2026-12-01', 1), point('2026-12-02', 3)],
    attempts_completed: [point('2026-12-01', 2), point('2026-12-02', 4)],
    revenue: [point('2026-12-01', 0), point('2026-12-02', 1_500_000)],
    ai_cost_usd: [point('2026-12-01', 0.2), point('2026-12-02', 0.22)],
  },
};
const PERSON = {
  learner_id: 5,
  full_name: 'Ada Obi',
  email: 'ada@example.com',
  account_kind: 'individual',
  state: 'active',
  created_at: '2026-11-01T09:00:00Z',
  suspended_at: null,
};
const ORGANISATION = {
  organisation_id: 8,
  name: 'Acme Ltd',
  state: 'active',
  members: 2,
  created_at: '2026-10-01T09:00:00Z',
  suspended_at: null,
  deleted_at: null,
};
const ORGANISATION_DETAIL = {
  ...ORGANISATION,
  industry: 'Software',
  size: null,
  country: 'NG',
  website: null,
  contact_email: null,
  users: [],
  candidates: 4,
  assessments: 1,
  attempts_submitted: 3,
  invitations: { sent: 5, accepted: 3, completed: 3, revoked: 1 },
  credits: { assessment: 10, ai: 20 },
  plan: null,
};
const page = <T,>(items: T[]) => ({ items, total: items.length, limit: 50, offset: 0 });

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

describe('the admin pages', () => {
  it('opens on the dashboard and sends the chosen dates', async () => {
    const calls = fakeApi({
      'GET /admin/me': () => ({ data: ADMIN }),
      'GET /admin/dashboard': () => ({ data: DASHBOARD }),
    });
    open('/');

    expect(await screen.findByRole('heading', { name: 'Dashboard' })).toBeInTheDocument();
    const revenue = (await screen.findByText('3 paid, 1 failed')).parentElement as HTMLElement;
    expect(within(revenue).getByText('₦15,000')).toBeInTheDocument();
    expect(screen.getByText('No budget set')).toBeInTheDocument();

    await userEvent.type(screen.getByLabelText('From'), '2026-12-01');
    await userEvent.click(screen.getByRole('button', { name: 'Show' }));

    await vi.waitFor(() =>
      expect(calls.filter((call) => call.path === '/admin/dashboard').at(-1)?.query).toEqual({
        since: '2026-12-01',
      }),
    );
  });

  it('searches people and suspends one after confirming', async () => {
    let state = 'active';
    const calls = fakeApi({
      'GET /admin/me': () => ({ data: ADMIN }),
      'GET /admin/users': () => ({ data: page([{ ...PERSON, state }]) }),
      'GET /admin/users/5': () => ({
        data: {
          ...PERSON,
          state,
          phone_number: null,
          organisation: null,
          results: [],
          learning_paths: 1,
          learning_paths_completed: 0,
          credits: 2,
          payments: [],
        },
      }),
      'POST /admin/users/5/suspend': () => {
        state = 'suspended';
        return { data: { ...PERSON, state } };
      },
    });
    open('/users');

    await userEvent.type(await screen.findByLabelText('Name or email'), 'ada');
    await userEvent.click(screen.getByRole('button', { name: 'Search' }));
    await vi.waitFor(() =>
      expect(calls.filter((call) => call.path === '/admin/users').at(-1)?.query.q).toBe('ada'),
    );

    await userEvent.click(await screen.findByRole('link', { name: 'Ada Obi' }));
    await userEvent.click(await screen.findByRole('button', { name: 'Suspend' }));
    const dialog = await screen.findByRole('dialog', { name: 'Suspend this account?' });
    expect(calls.some((call) => call.method === 'POST')).toBe(false);
    await userEvent.click(within(dialog).getByRole('button', { name: 'Suspend' }));

    expect(await screen.findByRole('button', { name: 'Lift suspension' })).toBeInTheDocument();
    expect(screen.getAllByText('Suspended').length).toBeGreaterThan(0);
  });

  it('deletes an organisation and says what was closed', async () => {
    fakeApi({
      'GET /admin/me': () => ({ data: ADMIN }),
      'GET /admin/organisations/8': () => ({ data: ORGANISATION_DETAIL }),
      'DELETE /admin/organisations/8': () => ({
        data: {
          organisation_id: 8,
          memberships_ended: 2,
          invitations_revoked: 1,
          invitation_credits_returned: 1,
          versions_retired: 1,
          result_links_revoked: 0,
          plan_cancelled: false,
        },
      }),
    });
    open('/organisations/8');

    expect(await screen.findByRole('heading', { name: /Acme Ltd/ })).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Delete organisation' }));
    const dialog = await screen.findByRole('dialog', { name: 'Delete this organisation?' });
    await userEvent.click(within(dialog).getByRole('button', { name: 'Delete organisation' }));

    expect(await screen.findByText(/2 accounts became individual/)).toBeInTheDocument();
    expect(screen.getByText(/1 credits returned/)).toBeInTheDocument();
  });

  it('lists organisations with a link to each', async () => {
    fakeApi({
      'GET /admin/me': () => ({ data: ADMIN }),
      'GET /admin/organisations': () => ({ data: page([ORGANISATION]) }),
    });
    open('/organisations');

    expect(await screen.findByRole('link', { name: 'Acme Ltd' })).toHaveAttribute(
      'href',
      '/organisations/8',
    );
  });

  it('shows what is unhealthy on the monitoring page', async () => {
    fakeApi({
      'GET /admin/me': () => ({ data: ADMIN }),
      'GET /admin/monitoring': () => ({
        data: {
          checked_at: '2026-12-18T10:00:00Z',
          database: { ok: true, latency_ms: 1.5 },
          jobs: {
            queued: 0,
            running: 0,
            succeeded: 9,
            dead: 1,
            oldest_queued_at: null,
            recent_dead: [
              {
                id: 3,
                kind: 'ai_advice',
                last_error: 'timeout',
                finished_at: '2026-12-18T09:00:00Z',
              },
            ],
          },
          ai: { configured: true, last_success_at: null, last_failure_at: null, failures_24h: 0 },
          payments: {
            configured: false,
            last_webhook_at: null,
            failed_24h: 0,
            pending_over_an_hour: 0,
          },
          recent_ai_failures: [],
        },
      }),
    });
    open('/monitoring');

    expect(await screen.findAllByText('Answering')).toHaveLength(2);
    expect(screen.getByText('1 dead')).toBeInTheDocument();
    expect(screen.getByText('No key')).toBeInTheDocument();
    expect(screen.getByText('timeout')).toBeInTheDocument();
  });

  it('checks an AI provider without ever showing a key', async () => {
    const calls = fakeApi({
      'GET /admin/me': () => ({ data: ADMIN }),
      'GET /admin/ai/providers': () => ({
        data: [
          {
            key: 'openai',
            configured: true,
            default_model: 'gpt-4.1-mini',
            fallback_model: null,
            last_success_at: null,
            last_failure_at: null,
            last_error_code: null,
          },
        ],
      }),
      'GET /admin/ai/failures': () => ({ data: page([]) }),
      'POST /admin/ai/providers/openai/validate': () => ({
        data: {
          key: 'openai',
          ok: true,
          model: 'gpt-4.1-mini',
          latency_ms: 120,
          error: null,
          checked_at: '2026-12-18T10:00:00Z',
        },
      }),
    });
    open('/ai/providers');

    await userEvent.click(await screen.findByRole('button', { name: 'Check the connection' }));

    expect(await screen.findByText('gpt-4.1-mini answered in 120 ms.')).toBeInTheDocument();
    expect(calls.find((call) => call.method === 'POST')?.body).toBeUndefined();
  });
});
