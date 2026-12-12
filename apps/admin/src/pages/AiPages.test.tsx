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
const PROVIDER = {
  id: 3,
  name: 'Main',
  kind: 'openai',
  base_url: null,
  key_last4: 'wxyz',
  capabilities: { json_schema: true, streaming: true, embeddings: true },
  status: 'verified',
  verified_at: '2026-12-12T09:00:00Z',
  last_error: null,
  created_at: '2026-12-12T09:00:00Z',
  updated_at: '2026-12-12T09:00:00Z',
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

describe('the AI pages', () => {
  it('adds a provider, sending the key once and showing only its last four characters', async () => {
    let providers: unknown[] = [];
    const calls = fakeApi({
      'GET /admin/me': () => ({ data: ADMIN }),
      'GET /admin/ai/providers': () => ({ data: providers }),
      'POST /admin/ai/providers': () => {
        providers = [PROVIDER];
        return { status: 201, data: PROVIDER };
      },
    });
    open('/ai/providers');

    await userEvent.click(await screen.findByRole('button', { name: 'New provider' }));
    await userEvent.type(screen.getByLabelText('Name'), 'Main');
    await userEvent.type(screen.getByLabelText('API key'), 'sk-test-abcdefwxyz');
    await userEvent.click(screen.getByRole('button', { name: 'Save and check the key' }));

    const table = await screen.findByRole('table', { name: 'AI providers' });
    expect(await within(table).findByText('••••wxyz')).toBeInTheDocument();
    expect(within(table).getByText('Key works')).toBeInTheDocument();
    expect(screen.queryByText(/sk-test-abcdefwxyz/)).not.toBeInTheDocument();
    expect(calls.find((call) => call.method === 'POST')?.body).toEqual({
      name: 'Main',
      kind: 'openai',
      api_key: 'sk-test-abcdefwxyz',
      base_url: null,
      capabilities: { json_schema: false, streaming: false, embeddings: false },
    });
  });

  it('refuses a compatible provider without an https address before calling the API', async () => {
    const calls = fakeApi({
      'GET /admin/me': () => ({ data: ADMIN }),
      'GET /admin/ai/providers': () => ({ data: [] }),
    });
    open('/ai/providers');

    await userEvent.click(await screen.findByRole('button', { name: 'New provider' }));
    await userEvent.type(screen.getByLabelText('Name'), 'Local');
    await userEvent.selectOptions(screen.getByLabelText('Kind'), 'compatible');
    await userEvent.type(screen.getByLabelText('Address'), 'http://llm.example.com/v1');
    await userEvent.type(screen.getByLabelText('API key'), 'a-long-enough-key');
    await userEvent.click(screen.getByRole('button', { name: 'Save and check the key' }));

    expect(await screen.findByRole('alert')).toBeInTheDocument();
    expect(calls.some((call) => call.method === 'POST')).toBe(false);
  });

  it('keeps the provider’s own credit apart from CareerLine’s estimate', async () => {
    fakeApi({
      'GET /admin/me': () => ({ data: ADMIN }),
      'GET /admin/ai/balance': () => ({
        data: {
          provider: 'Main',
          provider_reported: {
            available: false,
            available_usd: null,
            source: null,
            reason: 'not exposed by this provider',
          },
          internal: {
            note: 'Estimated from CareerLine’s own usage records',
            spent_today_usd: '1.25',
            spent_this_month_usd: '12.50',
            platform_monthly_limit_usd: '100',
            remaining_this_month_usd: '87.50',
            projected_month_usd: '31.00',
          },
        },
      }),
      'GET /admin/ai/budgets': () => ({ data: [] }),
      'GET /admin/ai/alerts': () => ({ data: [] }),
      'GET /admin/ai/usage': () => ({
        data: { group_by: 'task', since: '2026-11-12', until: '2026-12-12', rows: [] },
      }),
    });
    open('/ai/usage');

    expect(
      await screen.findByText('Main credit: not exposed by this provider'),
    ).toBeInTheDocument();
    expect(screen.getByText('Estimated from CareerLine’s own usage records.')).toBeInTheDocument();
    expect(screen.getByText('Left of the monthly budget')).toBeInTheDocument();
  });
});
