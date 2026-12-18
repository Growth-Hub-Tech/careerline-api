import type { HeatmapGrouping } from '@careerline/shared';

// One place for every cache key. Keys nest, so invalidating a prefix (['organisation']) refreshes
// everything under it.
export const queryKeys = {
  account: ['account'] as const,
  features: ['features'] as const,
  referrals: ['referrals'] as const,

  organisation: {
    all: ['organisation'] as const,
    me: ['organisation', 'me'] as const,
    users: ['organisation', 'users'] as const,
    members: ['organisation', 'members'] as const,
    audits: ['organisation', 'audits'] as const,
    billing: ['organisation', 'billing'] as const,
    audit: (auditId: number) => ['organisation', 'audits', auditId] as const,
    auditDeltas: (auditId: number) => ['organisation', 'audits', auditId, 'deltas'] as const,
    heatmaps: ['organisation', 'heatmap'] as const,
    heatmap: (groupBy: HeatmapGrouping, auditId: number | undefined) =>
      ['organisation', 'heatmap', groupBy, auditId ?? null] as const,
    targets: ['organisation', 'targets'] as const,
    onboarding: ['organisation', 'onboarding'] as const,
    assessments: ['organisation', 'assessments'] as const,
    assessmentList: (archived: boolean) =>
      ['organisation', 'assessments', 'list', archived] as const,
    assessment: (assessmentId: number) => ['organisation', 'assessments', assessmentId] as const,
    assessmentVersion: (assessmentId: number, versionId: number) =>
      ['organisation', 'assessments', assessmentId, 'versions', versionId] as const,
    assessmentPreview: (assessmentId: number, versionId: number) =>
      ['organisation', 'assessments', assessmentId, 'versions', versionId, 'preview'] as const,
    assessmentInvitations: (assessmentId: number) =>
      ['organisation', 'assessments', assessmentId, 'invitations'] as const,
    assessmentResults: (assessmentId: number, versionId: number | null) =>
      ['organisation', 'assessments', assessmentId, 'results', versionId] as const,
    assessmentResult: (assessmentId: number, attemptId: number) =>
      ['organisation', 'assessments', assessmentId, 'result', attemptId] as const,
    assessmentCompare: (assessmentId: number, attemptIds: readonly number[]) =>
      ['organisation', 'assessments', assessmentId, 'compare', attemptIds] as const,
    accommodation: (invitationId: number) =>
      ['organisation', 'invitations', invitationId, 'accommodation'] as const,
    invitationBatch: (assessmentId: number, batchId: number) =>
      ['organisation', 'assessments', assessmentId, 'batches', batchId] as const,
    // under assessments, so any invitation change refreshes it
    candidateInvitations: (filters: object) =>
      ['organisation', 'assessments', 'candidate-invitations', filters] as const,
  },

  assessmentAttempt: (attemptId: number) => ['assessment-attempts', attemptId] as const,
  resultSharing: (kind: 'skill_test' | 'assessment', id: number) => ['sharing', kind, id] as const,
  notifications: ['notifications'] as const,
  verifiedResult: (resultNumber: string) => ['verify', resultNumber] as const,

  roles: {
    list: ['roles', 'list'] as const,
    detail: (roleId: number) => ['roles', roleId] as const,
    titles: ['roles', 'titles'] as const,
  },

  programmes: {
    detail: (programmeId: number) => ['programmes', programmeId] as const,
    forRole: (roleId: number) => ['programmes', 'role', roleId] as const,
  },

  beginner: {
    intake: ['beginner', 'intake'] as const,
    recommendations: ['beginner', 'recommendations'] as const,
  },

  profile: {
    detail: ['profile'] as const,
    skills: ['profile', 'skills'] as const,
    skillHistory: (skillId: number) => ['profile', 'skills', 'history', skillId] as const,
  },

  catalog: {
    skills: ['skills'] as const,
    tests: ['tests', 'list'] as const,
    test: (testId: number) => ['tests', testId] as const,
    allAccess: ['test-access'] as const,
    access: (testId: number) => ['test-access', testId] as const,
  },

  attempts: {
    monitoring: ['attempts', 'monitoring'] as const,
    attempt: (attemptId: number) => ['attempts', attemptId] as const,
    review: (attemptId: number) => ['attempts', attemptId, 'review'] as const,
  },

  results: {
    list: ['results', 'list'] as const,
    detail: (resultId: number) => ['results', resultId] as const,
    report: (resultId: number) => ['results', resultId, 'report'] as const,
  },

  learning: {
    all: ['learning'] as const,
    paths: ['learning', 'paths'] as const,
    path: (pathId: number) => ['learning', 'paths', pathId] as const,
    progress: (skillId: number) => ['learning', 'progress', skillId] as const,
  },

  recruiter: {
    candidates: ['recruiter', 'candidates'] as const,
    candidate: (candidateId: number) => ['recruiter', 'candidates', candidateId] as const,
    candidateReport: (candidateId: number) =>
      ['recruiter', 'candidates', candidateId, 'report'] as const,
    invitations: ['recruiter', 'invitations'] as const,
  },

  invitation: (token: string) => ['invitation', token] as const,
  receivedInvitations: ['invitations', 'received'] as const,

  payments: {
    credits: ['credits'] as const,
    list: ['payments', 'list'] as const,
    payment: (reference: string) => ['payments', reference] as const,
    creditPacks: ['credit-packs'] as const,
    plans: ['plans'] as const,
    subscription: ['subscription'] as const,
    catalogue: ['billing-catalogue'] as const,
    invoice: (reference: string) => ['payments', reference, 'invoice'] as const,
  },

  privacy: {
    consents: ['privacy', 'consents'] as const,
    deletion: ['privacy', 'deletion'] as const,
    dataExport: (exportId: number) => ['privacy', 'exports', exportId] as const,
  },
};
