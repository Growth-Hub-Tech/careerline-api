import { act, render, screen } from '@testing-library/react';
import { QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter } from 'react-router-dom';
import { apiGet } from '../../../lib/api';
import { queryClient } from '../../../lib/api/queryClient';
import { queryKeys } from '../../../lib/api/queryKeys';
import { OnboardingChecklist } from './OnboardingChecklist';

vi.mock('../../../lib/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../../lib/api')>()),
  apiGet: vi.fn(),
}));

const ORGANISATION = {
  organisation_id: 7,
  name: 'Acme',
  description: null,
  website: null,
  country: null,
};

const total = (count: number) => ({ items: [], total: count, limit: 1, offset: 0 });

const answer = ({ profile = false, roster = 0, users = 1, audits = 0 }) =>
  vi.mocked(apiGet).mockImplementation((path: string) => {
    if (path === '/organisations/me')
      return Promise.resolve({ ...ORGANISATION, country: profile ? 'Nigeria' : null });
    if (path.endsWith('/members')) return Promise.resolve(total(roster));
    if (path.endsWith('/audits')) return Promise.resolve(total(audits));
    if (path.endsWith('/users')) return Promise.resolve({ items: Array.from({ length: users }) });
    return Promise.reject(new Error(`unexpected ${path}`));
  });

const setup = () =>
  render(
    <QueryClientProvider client={queryClient}>
      <MemoryRouter>
        <OnboardingChecklist />
      </MemoryRouter>
    </QueryClientProvider>,
  );

afterEach(() => {
  queryClient.clear();
  vi.mocked(apiGet).mockReset();
});

describe('OnboardingChecklist', () => {
  it('links each step still to do and marks the done ones', async () => {
    answer({ roster: 12 });
    setup();

    expect(await screen.findByText('1 of 4 done')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Describe your organisation' })).toHaveAttribute(
      'href',
      '/settings',
    );
    expect(screen.queryByRole('link', { name: 'Upload your staff list' })).not.toBeInTheDocument();
    expect(screen.getByText('Upload your staff list')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Invite a colleague to help' })).toHaveAttribute(
      'href',
      '/users',
    );
    expect(screen.getByRole('link', { name: 'Start your first team audit' })).toBeInTheDocument();
    // Only one row is read from each list, whatever its size
    expect(apiGet).toHaveBeenCalledWith(
      '/organisations/7/members',
      expect.objectContaining({ query: { limit: 1, offset: 0 } }),
    );
  });

  it('disappears once every step is done', async () => {
    answer({ profile: true, roster: 3, users: 2, audits: 1 });
    const { container } = setup();

    // It shows nothing while loading too, so wait for the answer before checking
    await vi.waitFor(() =>
      expect(queryClient.getQueryState(queryKeys.organisation.onboarding)?.status).toBe('success'),
    );
    await act(() => Promise.resolve());
    expect(container).toBeEmptyDOMElement();
  });
});
