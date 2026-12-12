import { queryOptions } from '@tanstack/react-query';
import {
  API_ROUTES,
  ApiError,
  createHttpClient,
  type AdminAccount,
  type AdminFeatureFlag,
  type AIAlert,
  type AIBalance,
  type AIBudget,
  type AIConfig,
  type AIPrice,
  type AIProvider,
  type AITask,
  type AIUsageReport,
  type AuditEntryPage,
  type BankFormat,
  type BankQuestion,
  type BankQuestionPage,
  type BankSkill,
} from '@careerline/shared';
import { queryClient } from './queryClient';

// Always the admin site's own address: Netlify (and the dev server) proxy /api to the API
export const API_BASE = '/api/v1';

export const adminKeys = {
  me: ['admin', 'me'] as const,
  featureFlags: ['admin', 'feature-flags'] as const,
  auditLog: (filters: AuditLogFilters) => ['admin', 'audit-log', filters] as const,
  // Every AI answer: one change can move several (a provider's status, the tasks' effective model)
  ai: ['admin', 'ai'] as const,
  // Every question bank answer: an edit or approval changes lists, counts and the detail
  bank: ['admin', 'question-bank'] as const,
};

export interface BankFilters {
  readonly offset: number;
  readonly skillId?: number;
  readonly format?: string;
  readonly status?: string;
  readonly search?: string;
}

export const BANK_PAGE_SIZE = 50;

export type AIUsageGroup =
  'provider' | 'model' | 'organisation' | 'learner' | 'assessment' | 'task' | 'feature' | 'day';

// A 401 on a signed-in request means the admin session ended: forget the admin, and the guard
// sends the browser to the sign-in page
const http = createHttpClient({
  baseUrl: API_BASE,
  isSignedIn: () => Boolean(queryClient.getQueryData(adminKeys.me)),
  onUnauthorized: () => queryClient.setQueryData(adminKeys.me, null),
});

export const { get: apiGet, post: apiPost, put: apiPut, patch: apiPatch } = http;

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

  aiProviders: () =>
    queryOptions({
      queryKey: [...adminKeys.ai, 'providers'],
      queryFn: ({ signal }) => apiGet<AIProvider[]>(API_ROUTES.admin.ai.providers, { signal }),
    }),

  aiConfig: () =>
    queryOptions({
      queryKey: [...adminKeys.ai, 'config'],
      queryFn: ({ signal }) => apiGet<AIConfig>(API_ROUTES.admin.ai.config, { signal }),
    }),

  aiTasks: () =>
    queryOptions({
      queryKey: [...adminKeys.ai, 'tasks'],
      queryFn: ({ signal }) => apiGet<AITask[]>(API_ROUTES.admin.ai.tasks, { signal }),
    }),

  aiPrices: () =>
    queryOptions({
      queryKey: [...adminKeys.ai, 'prices'],
      queryFn: ({ signal }) => apiGet<AIPrice[]>(API_ROUTES.admin.ai.prices, { signal }),
    }),

  aiBudgets: () =>
    queryOptions({
      queryKey: [...adminKeys.ai, 'budgets'],
      queryFn: ({ signal }) => apiGet<AIBudget[]>(API_ROUTES.admin.ai.budgets, { signal }),
    }),

  aiAlerts: () =>
    queryOptions({
      queryKey: [...adminKeys.ai, 'alerts'],
      queryFn: ({ signal }) => apiGet<AIAlert[]>(API_ROUTES.admin.ai.alerts, { signal }),
    }),

  aiBalance: () =>
    queryOptions({
      queryKey: [...adminKeys.ai, 'balance'],
      queryFn: ({ signal }) => apiGet<AIBalance>(API_ROUTES.admin.ai.balance, { signal }),
    }),

  aiUsage: (groupBy: AIUsageGroup, days: number) =>
    queryOptions({
      queryKey: [...adminKeys.ai, 'usage', groupBy, days],
      queryFn: ({ signal }) =>
        apiGet<AIUsageReport>(API_ROUTES.admin.ai.usage, {
          signal,
          query: {
            group_by: groupBy,
            since: new Date(Date.now() - days * 86_400_000).toISOString(),
          },
        }),
    }),

  bankFormats: () =>
    queryOptions({
      queryKey: [...adminKeys.bank, 'formats'],
      queryFn: ({ signal }) =>
        apiGet<BankFormat[]>(API_ROUTES.admin.questionBank.formats, { signal }),
      staleTime: Infinity,
    }),

  bankSkills: () =>
    queryOptions({
      queryKey: [...adminKeys.bank, 'skills'],
      queryFn: ({ signal }) =>
        apiGet<BankSkill[]>(API_ROUTES.admin.questionBank.skills, { signal }),
    }),

  bankQuestions: (filters: BankFilters) =>
    queryOptions({
      queryKey: [...adminKeys.bank, 'questions', filters],
      queryFn: ({ signal }) =>
        apiGet<BankQuestionPage>(API_ROUTES.admin.questionBank.questions, {
          signal,
          query: {
            limit: BANK_PAGE_SIZE,
            offset: filters.offset,
            skill_id: filters.skillId,
            format: filters.format,
            status: filters.status,
            q: filters.search,
          },
        }),
    }),

  bankQuestion: (questionId: number) =>
    queryOptions({
      queryKey: [...adminKeys.bank, 'question', questionId],
      queryFn: ({ signal }) =>
        apiGet<BankQuestion>(API_ROUTES.admin.questionBank.question(questionId), { signal }),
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
