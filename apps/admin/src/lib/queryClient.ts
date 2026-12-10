import { QueryClient } from '@tanstack/react-query';
import { ApiError } from '@careerline/shared';

// A dropped connection or a server error is worth one more try; a 4xx will not change
export const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      staleTime: 30_000,
      refetchOnWindowFocus: false,
      retry: (failureCount, error) =>
        failureCount < 1 && error instanceof ApiError && (error.isNetwork || error.status >= 500),
    },
    mutations: { retry: false },
  },
});
