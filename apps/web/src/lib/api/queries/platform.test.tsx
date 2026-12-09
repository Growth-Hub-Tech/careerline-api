import { renderHook, waitFor } from '@testing-library/react';
import { QueryClient, QueryClientProvider, useQuery } from '@tanstack/react-query';
import type { ReactNode } from 'react';
import { apiGet } from '..';
import { featureQueries, useFeature } from './platform';

vi.mock('..', async (importOriginal) => ({
  ...(await importOriginal<typeof import('..')>()),
  apiGet: vi.fn(),
}));

// One cache shared by every hook in a test, as in the app
const withCache = () => {
  const client = new QueryClient({ defaultOptions: { queries: { retry: false } } });
  return ({ children }: { children: ReactNode }) => (
    <QueryClientProvider client={client}>{children}</QueryClientProvider>
  );
};

describe('useFeature', () => {
  beforeEach(() => {
    vi.mocked(apiGet).mockReset();
  });

  it('is on only for a flag the API says is on', async () => {
    vi.mocked(apiGet).mockResolvedValue({ features: { builder: true, monitoring: false } });
    const wrapper = withCache();
    const on = renderHook(() => useFeature('builder'), { wrapper });
    await waitFor(() => expect(on.result.current).toBe(true));
    expect(vi.mocked(apiGet).mock.calls[0]?.[0]).toBe('/features');

    const off = renderHook(() => useFeature('monitoring'), { wrapper });
    const unknown = renderHook(() => useFeature('not-a-flag'), { wrapper });
    expect(vi.mocked(apiGet)).toHaveBeenCalledTimes(1);
    expect(off.result.current).toBe(false);
    expect(unknown.result.current).toBe(false);
  });

  it('stays off when the request fails', async () => {
    vi.mocked(apiGet).mockRejectedValue(new Error('offline'));
    const { result } = renderHook(
      () => ({ on: useFeature('builder'), query: useQuery(featureQueries.all()) }),
      { wrapper: withCache() },
    );
    await waitFor(() => expect(result.current.query.isError).toBe(true));
    expect(result.current.on).toBe(false);
  });
});
