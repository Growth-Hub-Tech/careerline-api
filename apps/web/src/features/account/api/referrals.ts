import { queryOptions, useMutation, useQueryClient } from '@tanstack/react-query';
import { API_ROUTES, type Referral, type ReferralCreate } from '@careerline/shared';
import { apiGet, apiPost } from '../../../lib/api';
import { STALE_TIME } from '../../../lib/api/queryClient';
import { queryKeys } from '../../../lib/api/queryKeys';

export const referralQueries = {
  mine: () =>
    queryOptions({
      queryKey: queryKeys.referrals,
      queryFn: ({ signal }) => apiGet<Referral[]>(API_ROUTES.referrals, { signal }),
      staleTime: STALE_TIME.record,
    }),
};

export const useCreateReferral = () => {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (request: ReferralCreate) => apiPost<Referral>(API_ROUTES.referrals, request),
    onSuccess: (created) =>
      client.setQueryData<Referral[]>(queryKeys.referrals, (links = []) => [created, ...links]),
  });
};
