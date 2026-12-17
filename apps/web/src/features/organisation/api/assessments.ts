import { keepPreviousData, queryOptions, useMutation, useQueryClient } from '@tanstack/react-query';
import { apiDelete, apiGet, apiPatch, apiPost, apiPut } from '../../../lib/api';
import { queryKeys } from '../../../lib/api/queryKeys';
import { POLL_INTERVAL } from '../../../lib/api/queryClient';
import { API_ROUTES } from '@careerline/shared';
import type {
  AIReport,
  Accommodation,
  AccommodationDecision,
  AssessmentInvitationCreate,
  AssessmentPreview,
  AssessmentQuestionInput,
  AssessmentSettings,
  AssessmentVersion,
  BulkInvitationCreate,
  CandidateInvitationPage,
  CandidateResult,
  CandidateResultDetail,
  CandidateResultPage,
  IntegrityReport,
  IntegrityReviewIn,
  Invitation,
  InvitationBatch,
  InvitationDeadline,
  InvitationStage,
  InvitationPage,
  OrgAssessmentCreate,
  OrgAssessmentDetail,
  OrgAssessmentPage,
  OrgAssessmentUpdate,
  ReportReviewIn,
} from '@careerline/shared';
import { organisationId } from './organisation';

const PAGE_SIZE = 100;
const R = API_ROUTES.orgAssessments;

// A draft being written by the AI is polled until it is done
const GENERATION_POLL_MS = 3000;

export const assessmentQueries = {
  list: (archived: boolean) =>
    queryOptions({
      queryKey: queryKeys.organisation.assessmentList(archived),
      queryFn: async ({ signal }) =>
        apiGet<OrgAssessmentPage>(API_ROUTES.organisations.assessments(await organisationId()), {
          query: { archived, limit: PAGE_SIZE, offset: 0 },
          signal,
        }),
    }),

  detail: (assessmentId: number) =>
    queryOptions({
      queryKey: queryKeys.organisation.assessment(assessmentId),
      queryFn: async ({ signal }) =>
        apiGet<OrgAssessmentDetail>(
          API_ROUTES.organisations.assessment(await organisationId(), assessmentId),
          { signal },
        ),
    }),

  version: (assessmentId: number, versionId: number) =>
    queryOptions({
      queryKey: queryKeys.organisation.assessmentVersion(assessmentId, versionId),
      queryFn: async ({ signal }) =>
        apiGet<AssessmentVersion>(R.version(await organisationId(), assessmentId, versionId), {
          signal,
        }),
      refetchInterval: (query) =>
        query.state.data?.generation_status === 'generating' ? GENERATION_POLL_MS : false,
    }),

  preview: (assessmentId: number, versionId: number) =>
    queryOptions({
      queryKey: queryKeys.organisation.assessmentPreview(assessmentId, versionId),
      queryFn: async ({ signal }) =>
        apiGet<AssessmentPreview>(R.preview(await organisationId(), assessmentId, versionId), {
          signal,
        }),
    }),

  invitations: (assessmentId: number) =>
    queryOptions({
      queryKey: queryKeys.organisation.assessmentInvitations(assessmentId),
      queryFn: async ({ signal }) =>
        apiGet<InvitationPage>(R.invitations(await organisationId(), assessmentId), {
          query: { limit: PAGE_SIZE, offset: 0 },
          signal,
        }),
    }),

  results: (assessmentId: number, versionId: number | null) =>
    queryOptions({
      queryKey: queryKeys.organisation.assessmentResults(assessmentId, versionId),
      queryFn: async ({ signal }) =>
        apiGet<CandidateResultPage>(R.results(await organisationId(), assessmentId), {
          query: { limit: PAGE_SIZE, offset: 0, ...(versionId ? { version_id: versionId } : {}) },
          signal,
        }),
      placeholderData: keepPreviousData,
    }),

  // 2 to 4 results of one version, in the order given (the API refuses mixed versions)
  compare: (assessmentId: number, attemptIds: readonly number[]) =>
    queryOptions({
      queryKey: queryKeys.organisation.assessmentCompare(assessmentId, attemptIds),
      queryFn: async ({ signal }) =>
        apiGet<CandidateResult[]>(R.compare(await organisationId(), assessmentId), {
          query: { attempt_ids: attemptIds },
          signal,
        }),
    }),

  result: (assessmentId: number, attemptId: number) =>
    queryOptions({
      queryKey: queryKeys.organisation.assessmentResult(assessmentId, attemptId),
      queryFn: async ({ signal }) =>
        apiGet<CandidateResultDetail>(R.result(await organisationId(), assessmentId, attemptId), {
          signal,
        }),
    }),
};

// Every change refreshes everything cached for that assessment (and the list)
const useRefresh = () => {
  const queryClient = useQueryClient();
  return () => queryClient.invalidateQueries({ queryKey: queryKeys.organisation.assessments });
};

export const useCreateAssessment = () => {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (data: OrgAssessmentCreate) =>
      apiPost<OrgAssessmentDetail>(
        API_ROUTES.organisations.assessments(await organisationId()),
        data,
      ),
    onSuccess: refresh,
  });
};

export const useUpdateAssessment = (assessmentId: number) => {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (data: OrgAssessmentUpdate) =>
      apiPatch<OrgAssessmentDetail>(
        API_ROUTES.organisations.assessment(await organisationId(), assessmentId),
        data,
      ),
    onSuccess: refresh,
  });
};

export const useArchiveAssessment = (assessmentId: number) => {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (archived: boolean) => {
      const oid = await organisationId();
      const path = archived ? R.archive(oid, assessmentId) : R.restore(oid, assessmentId);
      return apiPost<OrgAssessmentDetail>(path);
    },
    onSuccess: refresh,
  });
};

type VersionAction = 'clone' | 'generate' | 'approve' | 'publish';

// One mutation per version step; each answers with the version it changed or created
export const useVersionAction = (assessmentId: number, action: VersionAction) => {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (versionId: number) =>
      apiPost<AssessmentVersion>(R[action](await organisationId(), assessmentId, versionId)),
    onSuccess: refresh,
  });
};

export const useSaveSettings = (assessmentId: number, versionId: number) => {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (settings: AssessmentSettings) =>
      apiPut<AssessmentVersion>(
        R.settings(await organisationId(), assessmentId, versionId),
        settings,
      ),
    onSuccess: refresh,
  });
};

interface QuestionChange {
  readonly questionId?: number;
  readonly question: AssessmentQuestionInput;
}

export const useSaveQuestion = (assessmentId: number, versionId: number) => {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async ({ questionId, question }: QuestionChange) => {
      const oid = await organisationId();
      return questionId === undefined
        ? apiPost<AssessmentVersion>(R.questions(oid, assessmentId, versionId), question)
        : apiPut<AssessmentVersion>(R.question(oid, assessmentId, versionId, questionId), question);
    },
    onSuccess: refresh,
  });
};

export const useDeleteQuestion = (assessmentId: number, versionId: number) => {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (questionId: number) =>
      apiDelete<AssessmentVersion>(
        R.question(await organisationId(), assessmentId, versionId, questionId),
      ),
    onSuccess: refresh,
  });
};

export const useRegenerateQuestion = (assessmentId: number, versionId: number) => {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (questionId: number) =>
      apiPost<AssessmentVersion>(
        R.regenerate(await organisationId(), assessmentId, versionId, questionId),
      ),
    onSuccess: refresh,
  });
};

export const useInviteToAssessment = (assessmentId: number) => {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: async (data: AssessmentInvitationCreate) =>
      apiPost<Invitation>(R.invitations(await organisationId(), assessmentId), data),
    onSuccess: refresh,
  });
};

// Many people at once go through the job queue: follow the batch until it is done
export const useQueueInvitations = (assessmentId: number) =>
  useMutation({
    mutationFn: async (data: BulkInvitationCreate) =>
      apiPost<InvitationBatch>(R.bulkJobs(await organisationId(), assessmentId), data),
  });

export const batchQueries = {
  batch: (assessmentId: number, batchId: number) =>
    queryOptions({
      queryKey: queryKeys.organisation.invitationBatch(assessmentId, batchId),
      queryFn: async ({ signal }) =>
        apiGet<InvitationBatch>(R.batch(await organisationId(), assessmentId, batchId), {
          signal,
        }),
      refetchInterval: (query) => (query.state.data?.status === 'queued' ? POLL_INTERVAL : false),
    }),
};

export const useChangeDeadline = () => {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: ({ invitationId, expiresAt }: { invitationId: number; expiresAt: string }) =>
      apiPatch<Invitation>(API_ROUTES.invitations.detail(invitationId), {
        expires_at: expiresAt,
      } satisfies InvitationDeadline),
    onSuccess: refresh,
  });
};

export const useRemindInvitation = () => {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (invitationId: number) =>
      apiPost<Invitation>(API_ROUTES.invitations.remind(invitationId)),
    onSuccess: refresh,
  });
};

export interface CandidateFilters {
  readonly q: string;
  readonly stage: InvitationStage | '';
  readonly assessmentId: number | null;
  readonly sort: 'newest' | 'oldest' | 'name' | 'score';
  readonly offset: number;
}

export const CANDIDATES_PAGE_SIZE = 50;

export const candidateQueries = {
  list: (filters: CandidateFilters) =>
    queryOptions({
      queryKey: queryKeys.organisation.candidateInvitations(filters),
      queryFn: async ({ signal }) =>
        apiGet<CandidateInvitationPage>(R.candidates(await organisationId()), {
          query: {
            ...(filters.q.trim() ? { q: filters.q.trim() } : {}),
            ...(filters.stage ? { stage: filters.stage } : {}),
            ...(filters.assessmentId ? { assessment_id: filters.assessmentId } : {}),
            sort: filters.sort,
            limit: CANDIDATES_PAGE_SIZE,
            offset: filters.offset,
          },
          signal,
        }),
      placeholderData: keepPreviousData,
    }),
};

export const useResendInvitation = () => {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (invitationId: number) =>
      apiPost<Invitation>(API_ROUTES.invitations.resend(invitationId)),
    onSuccess: refresh,
  });
};

export const useRevokeAssessmentInvitation = () => {
  const refresh = useRefresh();
  return useMutation({
    mutationFn: (invitationId: number) =>
      apiPost<Invitation>(API_ROUTES.invitations.revoke(invitationId)),
    onSuccess: refresh,
  });
};

export const useMakeAiReport = (assessmentId: number, attemptId: number) => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async () =>
      apiPost<CandidateResultDetail>(R.aiReport(await organisationId(), assessmentId, attemptId)),
    onSuccess: (detail) =>
      queryClient.setQueryData(
        queryKeys.organisation.assessmentResult(assessmentId, attemptId),
        detail,
      ),
  });
};

// A team member's note on the AI report; writing a new report clears it
export const useReviewReport = (assessmentId: number, attemptId: number) => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: async (review: ReportReviewIn) =>
      apiPost<AIReport>(R.reportReview(await organisationId(), assessmentId, attemptId), review),
    onSuccess: (report) =>
      queryClient.setQueryData<CandidateResultDetail>(
        queryKeys.organisation.assessmentResult(assessmentId, attemptId),
        (detail) => (detail ? { ...detail, ai_report: report } : detail),
      ),
  });
};

export const useReviewIntegrity = (assessmentId: number, attemptId: number) => {
  const queryClient = useQueryClient();
  const key = queryKeys.organisation.assessmentResult(assessmentId, attemptId);
  return useMutation({
    mutationFn: async (review: IntegrityReviewIn) =>
      apiPost<IntegrityReport>(
        R.integrityReview(await organisationId(), assessmentId, attemptId),
        review,
      ),
    onSuccess: (integrity) => {
      queryClient.setQueryData<CandidateResultDetail>(key, (detail) =>
        detail ? { ...detail, integrity, integrity_status: integrity.integrity_status } : detail,
      );
      // the results table shows the integrity status too
      return queryClient.invalidateQueries({
        queryKey: ['organisation', 'assessments', assessmentId, 'results'],
      });
    },
  });
};

export const accommodationQueries = {
  detail: (invitationId: number) =>
    queryOptions({
      queryKey: queryKeys.organisation.accommodation(invitationId),
      queryFn: ({ signal }) =>
        apiGet<Accommodation>(API_ROUTES.invitations.accommodation(invitationId), { signal }),
    }),
};

export const useDecideAccommodation = (assessmentId: number, invitationId: number) => {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (decision: AccommodationDecision) =>
      apiPatch<Accommodation>(API_ROUTES.invitations.accommodation(invitationId), decision),
    onSuccess: (accommodation) => {
      queryClient.setQueryData(queryKeys.organisation.accommodation(invitationId), accommodation);
      return queryClient.invalidateQueries({
        queryKey: queryKeys.organisation.assessmentInvitations(assessmentId),
      });
    },
  });
};

// The CSV path, for a download link (the session cookie goes with it)
export const resultsCsvPath = async (assessmentId: number, versionId: number | null) => {
  const path = R.resultsCsv(await organisationId(), assessmentId);
  return versionId ? `${path}?version_id=${versionId}` : path;
};
