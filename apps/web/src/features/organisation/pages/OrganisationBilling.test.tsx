import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import {
  API_ROUTES,
  type Catalogue,
  type OrganisationBilling as Billing,
} from '@careerline/shared';
import { apiGet } from '../../../lib/api';
import { queryClient } from '../../../lib/api/queryClient';
import { OrganisationBilling } from './OrganisationBilling';

vi.mock('../../../lib/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../../lib/api')>()),
  apiGet: vi.fn(),
}));

const NGN = (amount: number) => ({ amount, currency: 'NGN' as const });

const BILLING: Billing = {
  organisation_id: 3,
  credits: { assessment: 4, ai: 12 },
  plan: null,
  entitlements: [],
  transactions: [
    {
      transaction_id: 1,
      change: -1,
      reason: 'invitation_sent',
      balance_after: 4,
      created_at: '2026-12-18T10:00:00Z',
      kind: 'assessment',
    },
  ],
  payments: {
    items: [
      {
        reference: 'cl_paid',
        status: 'refunded',
        item_type: 'credit_pack',
        item_id: 3,
        description: 'Team credit pack',
        amount: NGN(4500000),
        credits_added: 60,
        created_at: '2026-12-17T10:00:00Z',
        paid_at: '2026-12-17T10:01:00Z',
        organisation_id: 3,
        invoice_number: 'CL-2026-000001',
        failure_reason: null,
      },
    ],
    total: 1,
    limit: 20,
    offset: 0,
  },
};

const CATALOGUE: Catalogue = {
  credit_packs: [{ pack_id: 4, name: 'AI Starter', credits: 50, price: NGN(1000000), kind: 'ai' }],
  plans: [],
  usage_prices: [
    {
      usage_key: 'org_invitation',
      kind: 'assessment',
      credits: 1,
      description: 'An invitation to an organisation assessment',
    },
  ],
};

const setup = (permissions: string[]) => {
  vi.mocked(apiGet).mockImplementation((path: string) => {
    const answers: Record<string, unknown> = {
      [API_ROUTES.organisations.me]: { organisation_id: 3 },
      [API_ROUTES.accounts.me]: { permissions },
      [API_ROUTES.billing.organisation(3)]: BILLING,
      [API_ROUTES.billing.catalogue]: CATALOGUE,
    };
    return Promise.resolve(answers[path]);
  });
  queryClient.clear();
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter>
        <OrganisationBilling />
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('OrganisationBilling', () => {
  it('shows the credits, prices, history and invoices', async () => {
    setup(['organisation.billing.read']);

    expect(await screen.findByText('Assessment credits')).toBeInTheDocument();
    expect(screen.getByText('12')).toBeInTheDocument();
    expect(
      screen.getByText('An invitation to an organisation assessment: 1 assessment credits'),
    ).toBeInTheDocument();
    const history = screen.getByRole('table', { name: 'Credit history' });
    expect(within(history).getByText('Sent an invitation')).toBeInTheDocument();
    const payments = screen.getByRole('table', { name: 'Payments' });
    expect(within(payments).getByText('Refunded')).toBeInTheDocument();
    expect(within(payments).getByRole('link', { name: 'CL-2026-000001' })).toHaveAttribute(
      'href',
      '/billing/invoices/cl_paid?organisation=3',
    );
    // a member who may only read sees nothing to buy
    expect(screen.queryByRole('button', { name: 'Buy' })).not.toBeInTheDocument();
  });

  it('offers what is on sale to a member who may buy', async () => {
    setup(['organisation.billing.read', 'organisation.billing.manage']);

    await userEvent.click(await screen.findByRole('button', { name: 'Buy' }));
    const dialog = await screen.findByRole('dialog', { name: 'Buy AI Starter' });
    expect(within(dialog).getByText('50 AI credits')).toBeInTheDocument();
  });
});
