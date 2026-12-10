import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { apiGet, apiPost } from '../../../lib/api';
import { ReferralLinks } from './ReferralLinks';

vi.mock('../../../lib/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../../lib/api')>()),
  apiGet: vi.fn(),
  apiPost: vi.fn(),
}));

const link = (code: string, signedUpAt: string | null = null) => ({
  code,
  url: `https://app-careerline.netlify.app/sign-up?ref=${code}`,
  invited_email: null,
  signed_up: signedUpAt !== null,
  signed_up_at: signedUpAt,
  created_at: '2026-12-01T09:00:00Z',
});

const setup = () =>
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <ReferralLinks />
    </QueryClientProvider>,
  );

afterEach(() => vi.resetAllMocks());

describe('ReferralLinks', () => {
  it('lists the links and whether someone joined with each', async () => {
    vi.mocked(apiGet).mockResolvedValue([link('used', '2026-12-03T10:00:00Z'), link('fresh')]);
    setup();

    expect(await screen.findByText('Not used yet')).toBeInTheDocument();
    expect(screen.getByText(/^Joined /)).toBeInTheDocument();
    // Only an unused link can still be shared
    expect(screen.getAllByRole('button', { name: 'Copy' })).toHaveLength(1);
  });

  it('makes a new link and shows it first', async () => {
    vi.mocked(apiGet).mockResolvedValue([]);
    vi.mocked(apiPost).mockResolvedValue(link('new1'));
    setup();

    await userEvent.click(await screen.findByRole('button', { name: 'Make a new link' }));

    expect(apiPost).toHaveBeenCalledWith('/referrals', {});
    expect(await screen.findByDisplayValue(link('new1').url)).toBeInTheDocument();
  });

  it('says so when the browser refuses to copy', async () => {
    vi.mocked(apiGet).mockResolvedValue([link('fresh')]);
    const writeText = vi.fn().mockRejectedValue(new Error('denied'));
    Object.defineProperty(navigator, 'clipboard', { value: { writeText }, configurable: true });
    setup();

    await userEvent.click(await screen.findByRole('button', { name: 'Copy' }));

    expect(await screen.findByRole('status')).toHaveTextContent('Select the link and copy it');
  });
});
