import { queryOptions, useMutation, useQueryClient } from '@tanstack/react-query';
import { apiGet, apiPatch, apiPost, apiPut } from '../../../lib/api';
import { queryKeys } from '../../../lib/api/queryKeys';
import { API_ROUTES } from '@careerline/shared';
import type {
  AssessmentAnswerSave,
  AssessmentAttemptState,
  ResultSharing,
  ResultSharingUpdate,
  VerifiedResult,
} from '@careerline/shared';

export const assessmentAttemptQueries = {
  attempt: (attemptId: number) =>
    queryOptions({
      queryKey: queryKeys.assessmentAttempt(attemptId),
      queryFn: ({ signal }) =>
        apiGet<AssessmentAttemptState>(API_ROUTES.assessmentAttempts.detail(attemptId), {
          signal,
        }),
    }),
};

export const useSaveAnswer = (attemptId: number) => {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (answer: AssessmentAnswerSave) =>
      apiPut<AssessmentAttemptState>(API_ROUTES.assessmentAttempts.answers(attemptId), answer),
    onSuccess: (state) => client.setQueryData(queryKeys.assessmentAttempt(attemptId), state),
  });
};

export const useSubmitAssessment = (attemptId: number) => {
  const client = useQueryClient();
  return useMutation({
    mutationFn: () =>
      apiPost<AssessmentAttemptState>(API_ROUTES.assessmentAttempts.submit(attemptId)),
    onSuccess: (state) => client.setQueryData(queryKeys.assessmentAttempt(attemptId), state),
  });
};

export const sharingQueries = {
  sharing: (resultId: number) =>
    queryOptions({
      queryKey: queryKeys.resultSharing(resultId),
      queryFn: ({ signal }) =>
        apiGet<ResultSharing>(API_ROUTES.results.sharing(resultId), { signal }),
    }),

  verify: (resultNumber: string) =>
    queryOptions({
      queryKey: queryKeys.verifiedResult(resultNumber),
      queryFn: ({ signal }) =>
        apiGet<VerifiedResult>(API_ROUTES.results.verify(resultNumber), { signal, auth: false }),
      retry: false,
    }),
};

export const useUpdateSharing = (resultId: number) => {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (change: ResultSharingUpdate) =>
      apiPatch<ResultSharing>(API_ROUTES.results.sharing(resultId), change),
    onSuccess: (sharing) => client.setQueryData(queryKeys.resultSharing(resultId), sharing),
  });
};
