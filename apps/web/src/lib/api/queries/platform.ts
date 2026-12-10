import { queryOptions, useQuery } from '@tanstack/react-query';
import { apiGet } from '..';
import { STALE_TIME } from '../queryClient';
import { queryKeys } from '../queryKeys';
import { API_ROUTES } from '@careerline/shared';
import type { Features } from '@careerline/shared';

// Feature flags (GET /features). The cache is cleared when the signed-in user changes, so an
// organisation's own flags never leak to the next person on the device.
export const featureQueries = {
  all: () =>
    queryOptions({
      queryKey: queryKeys.features,
      queryFn: ({ signal }) => apiGet<Features>(API_ROUTES.features, { signal }),
      staleTime: STALE_TIME.reference,
    }),
};

// Whether a large feature is on for the caller. Off while loading or when the request fails:
// a screen behind a flag stays hidden rather than flashing. The API checks the same flag.
export const useFeature = (key: string): boolean => {
  const { data } = useQuery(featureQueries.all());
  return data?.features[key] === true;
};
