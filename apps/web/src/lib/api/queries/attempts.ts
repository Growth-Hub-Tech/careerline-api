import { queryOptions, useMutation, useQueryClient, type QueryClient } from '@tanstack/react-query';
import { waitForReport } from '../../tests/report';
import { apiGet, apiPatch, apiPost } from '..';
import { fetchAll, idempotencyHeaders, retryLostReply } from '@careerline/shared';
import { queryKeys } from '../queryKeys';
import { STALE_TIME } from '../queryClient';
import { API_ROUTES } from '@careerline/shared';
import type {
  AnswerRequest,
  AttemptReview,
  AttemptState,
  MonitoringNotice,
  ResultDetail,
  ResultPage,
  ResultReport,
} from '@careerline/shared';

const PAGE_SIZE = 50;

export const attemptQueries = {
  // What a skill test records, shown before it starts
  monitoring: () =>
    queryOptions({
      queryKey: queryKeys.attempts.monitoring,
      queryFn: ({ signal }) =>
        apiGet<MonitoringNotice>(API_ROUTES.attempts.monitoring, { signal, auth: false }),
      staleTime: STALE_TIME.reference,
    }),

  // The attempt as it stands: the question being asked, or how it ended
  attempt: (attemptId: number) =>
    queryOptions({
      queryKey: queryKeys.attempts.attempt(attemptId),
      queryFn: ({ signal }) =>
        apiGet<AttemptState>(API_ROUTES.attempts.question(attemptId), { signal }),
    }),

  review: (attemptId: number) =>
    queryOptions({
      queryKey: queryKeys.attempts.review(attemptId),
      queryFn: ({ signal }) =>
        apiGet<AttemptReview>(API_ROUTES.attempts.review(attemptId), { signal }),
    }),
};

export const resultQueries = {
  list: () =>
    queryOptions({
      queryKey: queryKeys.results.list,
      queryFn: ({ signal }) =>
        fetchAll((offset) =>
          apiGet<ResultPage>(API_ROUTES.results.list, {
            query: { limit: PAGE_SIZE, offset },
            signal,
          }),
        ),
    }),

  detail: (resultId: number) =>
    queryOptions({
      queryKey: queryKeys.results.detail(resultId),
      queryFn: ({ signal }) =>
        apiGet<ResultDetail>(API_ROUTES.results.detail(resultId), { signal }),
    }),

  report: (resultId: number) =>
    queryOptions({
      queryKey: queryKeys.results.report(resultId),
      queryFn: ({ signal }) =>
        apiGet<ResultReport>(API_ROUTES.results.report(resultId), { signal }),
    }),
};

// Starting spends a credit (or uses the plan), so what the user can afford changes
const refreshSpending = (client: QueryClient) =>
  Promise.all([
    client.invalidateQueries({ queryKey: queryKeys.payments.credits }),
    client.invalidateQueries({ queryKey: queryKeys.catalog.allAccess }),
  ]);

export const useStartAttempt = () => {
  const client = useQueryClient();
  return useMutation({
    // claimedLevel: the level the person says they have; kept beside the result, never scored
    // monitoringConsent: the notice's consent_version the person agreed to (none: not monitored)
    mutationFn: ({
      skillId,
      claimedLevel,
      monitoringConsent,
    }: {
      skillId: number;
      claimedLevel?: string;
      monitoringConsent?: string;
    }) =>
      apiPost<AttemptState>(API_ROUTES.attempts.start, {
        skill_id: skillId,
        ...(claimedLevel ? { declared_level: claimedLevel } : {}),
        ...(monitoringConsent ? { monitoring_consent_version: monitoringConsent } : {}),
      }),
    onSuccess: (attempt) => {
      client.setQueryData(queryKeys.attempts.attempt(attempt.attempt_id), attempt);
      return refreshSpending(client);
    },
  });
};

// A finished attempt adds a result and moves the skill profile
export const useAnswer = (attemptId: number) => {
  const client = useQueryClient();
  return useMutation({
    // One key per question and option: a retry after a lost reply gets the first answer back
    // instead of 409 not_current_question
    mutationFn: (answer: AnswerRequest) =>
      apiPost<AttemptState>(API_ROUTES.attempts.answer(attemptId), answer, {
        headers: idempotencyHeaders(
          `answer-${attemptId}-${answer.question_id}-${answer.selected_option_id}`,
        ),
      }),
    retry: retryLostReply,
    onSuccess: (attempt) => {
      client.setQueryData(queryKeys.attempts.attempt(attemptId), attempt);
      if (attempt.status === 'in_progress') return undefined;
      return Promise.all([
        client.invalidateQueries({ queryKey: queryKeys.results.list }),
        client.invalidateQueries({ queryKey: queryKeys.profile.skills }),
        client.invalidateQueries({ queryKey: queryKeys.payments.credits }),
      ]);
    },
  });
};

export const useCancelAttempt = () => {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (attemptId: number) => apiPatch<unknown>(API_ROUTES.attempts.cancel(attemptId)),
    onSuccess: (_reply, attemptId) => {
      client.removeQueries({ queryKey: queryKeys.attempts.attempt(attemptId) });
      return client.invalidateQueries({ queryKey: queryKeys.catalog.allAccess });
    },
  });
};

// The PDF is made in the background: wait for it, and ask for it again if making it failed
export const useDownloadReport = (resultId: number) => {
  const client = useQueryClient();
  return useMutation({
    mutationFn: async () => {
      const load = () => client.fetchQuery({ ...resultQueries.report(resultId), staleTime: 0 });
      const report = await waitForReport(load);
      if (report.status !== 'failed') return report;

      const regenerating = await apiPost<ResultReport>(API_ROUTES.results.report(resultId));
      client.setQueryData(queryKeys.results.report(resultId), regenerating);
      return waitForReport(load);
    },
  });
};
