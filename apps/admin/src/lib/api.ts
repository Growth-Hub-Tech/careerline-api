import { queryOptions } from '@tanstack/react-query';
import {
  API_ROUTES,
  ApiError,
  createHttpClient,
  type AdminAccount,
  type AdminFeatureFlag,
  type AuditEntryPage,
} from '@careerline/shared';
import { queryClient } from './queryClient';

// Always the admin site's own address: Netlify (and the dev server) proxy /api to the API
export const API_BASE = '/api/v1';

export const adminKeys = {
  me: ['admin', 'me'] as const,
  featureFlags: ['admin', 'feature-flags'] as const,
  auditLog: (filters: AuditLogFilters) => ['admin', 'audit-log', filters] as const,
};

// A 401 on a signed-in request means the admin session ended: forget the admin, and the guard
// sends the browser to the sign-in page
const http = createHttpClient({
  baseUrl: API_BASE,
  isSignedIn: () => Boolean(queryClient.getQueryData(adminKeys.me)),
  onUnauthorized: () => queryClient.setQueryData(adminKeys.me, null),
});

export const { get: apiGet, post: apiPost, put: apiPut } = http;

export interface AuditLogFilters {
  readonly offset: number;
  readonly action?: string;
  readonly actorKind?: 'account' | 'admin' | 'system';
}

export const AUDIT_PAGE_SIZE = 50;

export const adminQueries = {
  // The signed-in admin, or null when nobody is signed in
  me: () =>
    queryOptions({
      queryKey: adminKeys.me,
      queryFn: async ({ signal }) => {
        try {
          return await apiGet<AdminAccount>(API_ROUTES.admin.me, { signal, auth: false });
        } catch (error) {
          if (error instanceof ApiError && error.status === 401) return null;
          throw error;
        }
      },
      staleTime: 5 * 60_000,
    }),

  featureFlags: () =>
    queryOptions({
      queryKey: adminKeys.featureFlags,
      queryFn: ({ signal }) =>
        apiGet<AdminFeatureFlag[]>(API_ROUTES.admin.featureFlags, { signal }),
    }),

  auditLog: (filters: AuditLogFilters) =>
    queryOptions({
      queryKey: adminKeys.auditLog(filters),
      queryFn: ({ signal }) =>
        apiGet<AuditEntryPage>(API_ROUTES.admin.auditLog, {
          signal,
          query: {
            limit: AUDIT_PAGE_SIZE,
            offset: filters.offset,
            action: filters.action || undefined,
            actor_kind: filters.actorKind,
          },
        }),
    }),
};
