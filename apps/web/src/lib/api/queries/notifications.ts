import { queryOptions, useMutation, useQueryClient } from '@tanstack/react-query';
import { apiGet, apiPost } from '..';
import { queryKeys } from '../queryKeys';
import { API_ROUTES } from '@careerline/shared';
import type { AppNotification } from '@careerline/shared';

const NOTIFICATIONS_POLL_MS = 60_000;

export const notificationQueries = {
  // In-app notices (CareerLine sends no email); fetching them marks them delivered
  list: () =>
    queryOptions({
      queryKey: queryKeys.notifications,
      queryFn: ({ signal }) => apiGet<AppNotification[]>(API_ROUTES.notifications.list, { signal }),
      refetchInterval: NOTIFICATIONS_POLL_MS,
    }),
};

export const useMarkNotificationSeen = () => {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (notificationId: number) =>
      apiPost<AppNotification>(API_ROUTES.notifications.seen(notificationId)),
    onSuccess: (seen) =>
      client.setQueryData<AppNotification[]>(queryKeys.notifications, (list) =>
        list?.map((item) => (item.notification_id === seen.notification_id ? seen : item)),
      ),
  });
};
