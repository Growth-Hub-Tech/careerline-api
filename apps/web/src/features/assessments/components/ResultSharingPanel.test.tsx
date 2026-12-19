import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import type { ResultSharing } from '@careerline/shared';
import { apiGet, apiPatch } from '../../../lib/api';
import { ResultSharingPanel } from './ResultSharingPanel';

vi.mock('../../../lib/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../../lib/api')>()),
  apiGet: vi.fn(),
  apiPatch: vi.fn(),
}));

const sharing = (data: Partial<ResultSharing> = {}): ResultSharing => ({
  result_id: 9,
  result_number: 'SKL-2026-000042',
  is_public: true,
  show_score: true,
  verify_url: 'https://app.example/verify/SKL-2026-000042',
  image_url: 'https://api.example/assessment-attempts/9/image.png',
  can_be_public: true,
  revoked_at: null,
  revoked_reason: null,
  ...data,
});

const setup = () =>
  render(
    <QueryClientProvider client={new QueryClient()}>
      <ResultSharingPanel target={{ kind: 'assessment', id: 9 }} />
    </QueryClientProvider>,
  );

const publicSwitch = () => screen.findByRole('checkbox', { name: /Public: anyone with the link/ });

describe('ResultSharingPanel', () => {
  beforeEach(() => {
    vi.mocked(apiGet).mockReset();
    vi.mocked(apiPatch).mockReset();
  });

  it('asks before withdrawing a public result, then withdraws it', async () => {
    vi.mocked(apiGet).mockResolvedValue(sharing());
    vi.mocked(apiPatch).mockResolvedValue(
      sharing({
        is_public: false,
        revoked_at: '2026-12-17T10:00:00Z',
        revoked_reason: 'owner_withdrew',
      }),
    );
    setup();
    await userEvent.click(await publicSwitch());
    expect(apiPatch).not.toHaveBeenCalled();
    await userEvent.click(screen.getByRole('button', { name: 'Withdraw' }));
    expect(apiPatch).toHaveBeenCalledWith('/assessment-attempts/9/sharing', { is_public: false });
    expect(await screen.findByText(/You withdrew it on/)).toBeInTheDocument();
    expect(await publicSwitch()).toBeDisabled();
  });

  it('keeps the switch off when the organisation does not allow sharing', async () => {
    vi.mocked(apiGet).mockResolvedValue(sharing({ is_public: false, can_be_public: false }));
    setup();
    expect(await publicSwitch()).toBeDisabled();
    expect(screen.getByText(/does not allow making results public/)).toBeInTheDocument();
  });
});
