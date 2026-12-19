import { queryOptions, useMutation, useQueryClient } from '@tanstack/react-query';
import { apiGet, apiPatch, apiPost, apiPut } from '../../../lib/api';
import { queryKeys } from '../../../lib/api/queryKeys';
import { API_ROUTES, idempotencyHeaders, newRequestKey, retryLostReply } from '@careerline/shared';
import type {
  Accommodation,
  AccommodationRequest,
  AssessmentAnswerSave,
  AssessmentAttemptState,
  IntegrityDecision,
  IntegrityEventBatch,
  ResultSharing,
  ResultSharingUpdate,
  ResultVerification,
} from '@careerline/shared';

const EVALUATION_POLL_MS = 10_000;

export const assessmentAttemptQueries = {
  attempt: (attemptId: number) =>
    queryOptions({
      queryKey: queryKeys.assessmentAttempt(attemptId),
      queryFn: ({ signal }) =>
        apiGet<AssessmentAttemptState>(API_ROUTES.assessmentAttempts.detail(attemptId), {
          signal,
        }),
      // written answers are marked after the submit: the score follows
      refetchInterval: (query) =>
        query.state.data?.evaluation_status === 'pending_evaluation' ? EVALUATION_POLL_MS : false,
    }),
};

// Each save and submit carries a fresh Idempotency-Key, kept when a lost reply is retried, so the
// retry is not applied twice
interface Keyed<T> {
  readonly key: string;
  readonly body: T;
}

export const useSaveAnswer = (attemptId: number) => {
  const client = useQueryClient();
  const mutation = useMutation({
    mutationFn: ({ key, body }: Keyed<AssessmentAnswerSave>) =>
      apiPut<AssessmentAttemptState>(API_ROUTES.assessmentAttempts.answers(attemptId), body, {
        headers: idempotencyHeaders(key),
      }),
    retry: retryLostReply,
    onSuccess: (state) => client.setQueryData(queryKeys.assessmentAttempt(attemptId), state),
  });
  return {
    ...mutation,
    save: (body: AssessmentAnswerSave) => mutation.mutate({ key: newRequestKey(), body }),
  };
};

export const useSubmitAssessment = (attemptId: number) => {
  const client = useQueryClient();
  const mutation = useMutation({
    mutationFn: (key: string) =>
      apiPost<AssessmentAttemptState>(API_ROUTES.assessmentAttempts.submit(attemptId), undefined, {
        headers: idempotencyHeaders(key),
      }),
    retry: retryLostReply,
    onSuccess: (state) => client.setQueryData(queryKeys.assessmentAttempt(attemptId), state),
  });
  return {
    ...mutation,
    submit: (onSettled: () => void) => mutation.mutate(newRequestKey(), { onSettled }),
  };
};

/** A shareable result: a skill test's result, or an organisation assessment's attempt. */
export interface SharingTarget {
  readonly kind: 'skill_test' | 'assessment';
  readonly id: number;
}

const ROUTES_OF = {
  skill_test: API_ROUTES.results,
  assessment: API_ROUTES.assessmentAttempts,
} as const;

export const sharingPaths = ({ kind, id }: SharingTarget) => ({
  sharing: ROUTES_OF[kind].sharing(id),
  image: ROUTES_OF[kind].image(id),
});

export const sharingQueries = {
  sharing: (target: SharingTarget) =>
    queryOptions({
      queryKey: queryKeys.resultSharing(target.kind, target.id),
      queryFn: ({ signal }) => apiGet<ResultSharing>(sharingPaths(target).sharing, { signal }),
    }),

  verify: (resultNumber: string) =>
    queryOptions({
      queryKey: queryKeys.verifiedResult(resultNumber),
      queryFn: ({ signal }) =>
        apiGet<ResultVerification>(API_ROUTES.results.verify(resultNumber), {
          signal,
          auth: false,
        }),
      retry: false,
    }),
};

export const useUpdateSharing = (target: SharingTarget) => {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (change: ResultSharingUpdate) =>
      apiPatch<ResultSharing>(sharingPaths(target).sharing, change),
    onSuccess: (sharing) =>
      client.setQueryData(queryKeys.resultSharing(target.kind, target.id), sharing),
  });
};

// keepalive: the page is closing, so the request must outlive it
export const sendIntegrityEvents = (
  eventsPath: string,
  batch: IntegrityEventBatch,
  keepalive: boolean,
) => apiPost<IntegrityDecision>(eventsPath, batch, { keepalive });

export const useRequestAccommodation = (token: string) => {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (request: AccommodationRequest) =>
      apiPost<Accommodation>(API_ROUTES.invitations.requestAccommodation(token), request),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.invitation(token) }),
  });
};
