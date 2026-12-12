import { render, screen } from '@testing-library/react';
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
const CONFIG = {
  default_model: null,
  embedding_model: null,
  fallback_model: null,
  environment_key_set: true,
  updated_at: null,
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
  it('says the key is on the server and saves only the models', async () => {
    const calls = fakeApi({
      'GET /admin/me': () => ({ data: ADMIN }),
      'GET /admin/ai/config': () => ({ data: CONFIG }),
      'PUT /admin/ai/config': () => ({ data: { ...CONFIG, default_model: 'gpt-4.1-mini' } }),
      'GET /admin/ai/tasks': () => ({ data: [] }),
      'GET /admin/ai/prices': () => ({ data: [] }),
    });
    open('/ai/settings');

    expect(await screen.findByText(/key set on the server \(OPENAI_API_KEY\)/)).toBeInTheDocument();
    expect(screen.queryByLabelText(/provider/i)).not.toBeInTheDocument();
    await userEvent.type(screen.getByLabelText('Default model'), 'gpt-4.1-mini');
    await userEvent.click(screen.getByRole('button', { name: 'Save settings' }));

    expect(await screen.findByText(/Saved\./)).toBeInTheDocument();
    expect(calls.find((call) => call.method === 'PUT')?.body).toEqual({
      default_model: 'gpt-4.1-mini',
      embedding_model: null,
      fallback_model: null,
    });
  });

  it('warns when the server has no OpenAI key', async () => {
    fakeApi({
      'GET /admin/me': () => ({ data: ADMIN }),
      'GET /admin/ai/config': () => ({ data: { ...CONFIG, environment_key_set: false } }),
      'GET /admin/ai/tasks': () => ({ data: [] }),
      'GET /admin/ai/prices': () => ({ data: [] }),
    });
    open('/ai/settings');

    expect(await screen.findByText(/OPENAI_API_KEY isn’t set on the server/)).toBeInTheDocument();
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
