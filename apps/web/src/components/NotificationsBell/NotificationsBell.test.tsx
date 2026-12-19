import { render, screen, waitFor } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import type { AppNotification } from '@careerline/shared';
import { apiGet, apiPost } from '../../lib/api';
import { NotificationsBell } from './NotificationsBell';

vi.mock('../../lib/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../lib/api')>()),
  apiGet: vi.fn(),
  apiPost: vi.fn(),
}));

const notice = (id: number, seen: boolean): AppNotification => ({
  notification_id: id,
  kind: 'invitation',
  title: `Notice ${id}`,
  body: null,
  invitation_id: 7,
  created_at: '2026-12-17T10:00:00Z',
  delivered_at: '2026-12-17T10:00:00Z',
  seen_at: seen ? '2026-12-17T11:00:00Z' : null,
  opened_at: null,
});

const setup = () =>
  render(
    <QueryClientProvider
      client={new QueryClient({ defaultOptions: { queries: { retry: false } } })}
    >
      <MemoryRouter>
        <NotificationsBell />
      </MemoryRouter>
    </QueryClientProvider>,
  );

describe('NotificationsBell', () => {
  beforeEach(() => {
    vi.mocked(apiGet).mockReset();
    vi.mocked(apiPost).mockReset();
  });

  it('counts the unseen notices and marks one seen', async () => {
    vi.mocked(apiGet).mockResolvedValue([notice(1, false), notice(2, true)]);
    vi.mocked(apiPost).mockResolvedValue(notice(1, true));
    setup();

    const bell = await screen.findByRole('button', { name: 'Notifications, 1 new' });
    await userEvent.click(bell);
    expect(screen.getByText('Notice 1')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Mark as seen' }));

    expect(vi.mocked(apiPost)).toHaveBeenCalledWith('/notifications/1/seen');
    await waitFor(() =>
      expect(screen.getByRole('button', { name: 'Notifications' })).toBeInTheDocument(),
    );
  });

  it('says so when there is nothing', async () => {
    vi.mocked(apiGet).mockResolvedValue([]);
    setup();
    await userEvent.click(await screen.findByRole('button', { name: 'Notifications' }));
    expect(screen.getByText('Nothing new.')).toBeInTheDocument();
  });
});
