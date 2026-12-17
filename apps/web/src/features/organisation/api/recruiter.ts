import { queryOptions, useMutation, useQueryClient } from '@tanstack/react-query';
import { apiGet, apiPost } from '../../../lib/api';
import { hasStatus } from '@careerline/shared';
import { fetchAll } from '@careerline/shared';
import { queryKeys } from '../../../lib/api/queryKeys';
import { API_ROUTES } from '@careerline/shared';
import type {
  Candidate,
  CandidateCreate,
  CandidatePage,
  CandidateReport,
  Invitation,
  InvitationAccept,
  InvitationCreate,
  InvitationPage,
  InvitationPublic,
  InvitationPublicPage,
} from '@careerline/shared';

const PAGE_SIZE = 50;

export const recruiterQueries = {
  candidates: () =>
    queryOptions({
      queryKey: queryKeys.recruiter.candidates,
      queryFn: ({ signal }) =>
        fetchAll((offset) =>
          apiGet<CandidatePage>(API_ROUTES.recruiter.candidates, {
            query: { limit: PAGE_SIZE, offset },
            signal,
          }),
        ),
    }),

  candidate: (candidateId: number) =>
    queryOptions({
      queryKey: queryKeys.recruiter.candidate(candidateId),
      queryFn: ({ signal }) =>
        apiGet<Candidate>(API_ROUTES.recruiter.candidate(candidateId), { signal }),
    }),

  // null until the candidate has finished a test and shared the result (the API says 404 or 409)
  candidateReport: (candidateId: number) =>
    queryOptions({
      queryKey: queryKeys.recruiter.candidateReport(candidateId),
      queryFn: async ({ signal }) => {
        try {
          return await apiGet<CandidateReport>(API_ROUTES.recruiter.candidateReport(candidateId), {
            signal,
          });
        } catch (error) {
          if (hasStatus(error, 404, 409)) return null;
          throw error;
        }
      },
    }),

  invitations: () =>
    queryOptions({
      queryKey: queryKeys.recruiter.invitations,
      queryFn: ({ signal }) =>
        fetchAll((offset) =>
          apiGet<InvitationPage>(API_ROUTES.invitations.list, {
            query: { limit: PAGE_SIZE, offset },
            signal,
          }),
        ),
    }),

  // The invitations sent to the signed-in account (any kind of account can be invited)
  receivedInvitations: () =>
    queryOptions({
      queryKey: queryKeys.receivedInvitations,
      queryFn: ({ signal }) =>
        fetchAll((offset) =>
          apiGet<InvitationPublicPage>(API_ROUTES.invitations.received, {
            query: { limit: PAGE_SIZE, offset },
            signal,
          }),
        ),
    }),

  // One invitation's page, opened from Tasks: it needs no session to show who invited them
  invitation: (token: string) =>
    queryOptions({
      queryKey: queryKeys.invitation(token),
      queryFn: ({ signal }) =>
        apiGet<InvitationPublic>(API_ROUTES.invitations.byToken(token), { auth: false, signal }),
      retry: false,
    }),
};

export const useAddCandidate = () => {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (candidate: CandidateCreate) =>
      apiPost<Candidate>(API_ROUTES.recruiter.candidates, candidate),
    onSuccess: () => client.invalidateQueries({ queryKey: queryKeys.recruiter.candidates }),
  });
};

// Sending a test spends a credit and can add a candidate
export const useSendInvitation = () => {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (invitation: InvitationCreate) =>
      apiPost<Invitation>(API_ROUTES.invitations.list, invitation),
    onSuccess: () =>
      Promise.all([
        client.invalidateQueries({ queryKey: queryKeys.recruiter.invitations }),
        client.invalidateQueries({ queryKey: queryKeys.recruiter.candidates }),
        client.invalidateQueries({ queryKey: queryKeys.payments.credits }),
      ]),
  });
};

export const useRevokeInvitation = () => {
  const client = useQueryClient();
  return useMutation({
    mutationFn: (invitationId: number) =>
      apiPost<Invitation>(API_ROUTES.invitations.revoke(invitationId)),
    onSuccess: (revoked) => {
      client.setQueryData<readonly Invitation[]>(queryKeys.recruiter.invitations, (list = []) =>
        list.map((item) => (item.invitation_id === revoked.invitation_id ? revoked : item)),
      );
      return client.invalidateQueries({ queryKey: queryKeys.payments.credits });
    },
  });
};

// Accepting starts the candidate's attempt; a reply without one cannot be continued
export const useAcceptInvitation = (token: string) => {
  const client = useQueryClient();
  return useMutation({
    // The consents the invitee ticked go with it (an organisation assessment needs them all),
    // and any level they say they have per skill (never scored)
    mutationFn: async (body: InvitationAccept) => {
      const accepted = await apiPost<InvitationPublic>(API_ROUTES.invitations.accept(token), body);
      if (accepted.attempt_id === null && accepted.assessment_attempt_id == null) {
        throw new Error('The test could not be started.');
      }
      return accepted;
    },
    onSuccess: (invitation) => {
      client.setQueryData(queryKeys.invitation(token), invitation);
      return Promise.all([
        client.invalidateQueries({ queryKey: queryKeys.receivedInvitations }),
        client.invalidateQueries({ queryKey: queryKeys.payments.credits }),
        client.invalidateQueries({ queryKey: queryKeys.catalog.allAccess }),
      ]);
    },
  });
};
