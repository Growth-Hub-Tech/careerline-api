// Every API address the site calls, relative to VITE_API_URL (…/api/v1). Checked against
// apps/api/openapi.json (the API's own contract) by routes.test.ts.
const segment = (value: string) => encodeURIComponent(value);

export const API_ROUTES = {
  auth: {
    login: '/auth/login',
    register: '/auth/register',
    logout: '/auth/logout',
  },
  accounts: {
    me: '/accounts/me',
    password: '/accounts/me/password',
    passwordReset: '/accounts/password-reset/confirm',
  },
  features: '/features',
  admin: {
    login: '/admin/auth/login',
    logout: '/admin/auth/logout',
    me: '/admin/me',
    password: '/admin/me/password',
    featureFlags: '/admin/feature-flags',
    featureFlag: (key: string) => `/admin/feature-flags/${segment(key)}`,
    auditLog: '/admin/audit-log',
    dashboard: '/admin/dashboard',
    monitoring: '/admin/monitoring',
    users: '/admin/users',
    user: (learnerId: number) => `/admin/users/${learnerId}`,
    suspendUser: (learnerId: number) => `/admin/users/${learnerId}/suspend`,
    unsuspendUser: (learnerId: number) => `/admin/users/${learnerId}/unsuspend`,
    organisations: '/admin/organisations',
    organisation: (organisationId: number) => `/admin/organisations/${organisationId}`,
    suspendOrganisation: (organisationId: number) =>
      `/admin/organisations/${organisationId}/suspend`,
    unsuspendOrganisation: (organisationId: number) =>
      `/admin/organisations/${organisationId}/unsuspend`,
    payments: '/admin/billing/payments',
    refund: (reference: string) => `/admin/billing/payments/${segment(reference)}/refund`,
    ai: {
      config: '/admin/ai/config',
      tasks: '/admin/ai/tasks',
      task: (taskKey: string) => `/admin/ai/tasks/${segment(taskKey)}`,
      prices: '/admin/ai/prices',
      budgets: '/admin/ai/budgets',
      budget: (budgetId: number) => `/admin/ai/budgets/${budgetId}`,
      alerts: '/admin/ai/alerts',
      usage: '/admin/ai/usage',
      balance: '/admin/ai/balance',
      providers: '/admin/ai/providers',
      validate: (key: string) => `/admin/ai/providers/${segment(key)}/validate`,
      failures: '/admin/ai/failures',
    },
    questionBank: {
      formats: '/admin/question-bank/formats',
      skills: '/admin/question-bank/skills',
      questions: '/admin/question-bank/questions',
      question: (questionId: number) => `/admin/question-bank/questions/${questionId}`,
      approve: (questionId: number) => `/admin/question-bank/questions/${questionId}/approve`,
      retire: (questionId: number) => `/admin/question-bank/questions/${questionId}/retire`,
      fill: (skillId: number) => `/admin/question-bank/skills/${skillId}/fill`,
    },
  },
  referrals: '/referrals',
  beginner: {
    intake: '/beginner-path/intake',
    recommendations: '/beginner-path/recommendations',
  },
  learning: {
    paths: '/learning/paths',
    path: (pathId: number) => `/learning/paths/${pathId}`,
    item: (pathId: number, itemId: number) => `/learning/paths/${pathId}/items/${itemId}`,
    progress: '/learning/progress',
  },
  programmes: {
    list: '/programmes',
    detail: (programmeId: number) => `/programmes/${programmeId}`,
    clicks: (programmeId: number) => `/programmes/${programmeId}/clicks`,
  },
  profile: {
    detail: '/profile',
    skills: '/profile/skills',
    skillHistory: '/profile/skills/history',
  },
  subscriptions: {
    plans: '/subscriptions/plans',
    subscribe: '/subscriptions',
    mine: '/subscriptions/me',
    cancel: '/subscriptions/me/cancel',
    resume: '/subscriptions/me/resume',
  },
  payments: {
    list: '/payments',
    creditPacks: '/payments/credit-packs',
    checkout: '/payments/checkout',
    detail: (reference: string) => `/payments/${segment(reference)}`,
    invoice: (reference: string) => `/payments/${segment(reference)}/invoice`,
    credits: '/credits',
  },
  billing: {
    catalogue: '/billing/catalogue',
    organisation: (organisationId: number) => `/organisations/${organisationId}/billing`,
    checkout: (organisationId: number) => `/organisations/${organisationId}/billing/checkout`,
    invoice: (organisationId: number, reference: string) =>
      `/organisations/${organisationId}/billing/payments/${segment(reference)}/invoice`,
  },
  privacy: {
    consents: '/privacy/consents',
    dataExports: '/privacy/data-exports',
    dataExport: (exportId: number) => `/privacy/data-exports/${exportId}`,
    accountDeletion: '/privacy/account-deletion',
  },
  catalog: {
    skills: '/skills/',
    tests: '/tests',
    test: (testId: number) => `/tests/${testId}`,
    access: (testId: number) => `/tests/${testId}/access`,
  },
  attempts: {
    start: '/attempts/start',
    question: (attemptId: number) => `/attempts/${attemptId}/question`,
    answer: (attemptId: number) => `/attempts/${attemptId}/answer`,
    review: (attemptId: number) => `/attempts/${attemptId}/review`,
    cancel: (attemptId: number) => `/attempts/${attemptId}/cancel`,
    monitoring: '/attempts/monitoring',
    integrityEvents: (attemptId: number) => `/attempts/${attemptId}/integrity-events`,
  },
  results: {
    list: '/results',
    detail: (resultId: number) => `/results/${resultId}`,
    report: (resultId: number) => `/results/${resultId}/report`,
    sharing: (resultId: number) => `/results/${resultId}/sharing`,
    image: (resultId: number) => `/results/${resultId}/image.png`,
    verify: (resultNumber: string) => `/public/results/${segment(resultNumber)}/verify`,
  },
  recruiter: {
    candidates: '/recruiter/candidates',
    candidate: (candidateId: number) => `/recruiter/candidates/${candidateId}`,
    candidateReport: (candidateId: number) => `/recruiter/candidates/${candidateId}/report`,
  },
  invitations: {
    list: '/invitations',
    received: '/invitations/received',
    revoke: (invitationId: number) => `/invitations/${invitationId}/revoke`,
    resend: (invitationId: number) => `/invitations/${invitationId}/resend`,
    detail: (invitationId: number) => `/invitations/${invitationId}`,
    remind: (invitationId: number) => `/invitations/${invitationId}/remind`,
    byToken: (token: string) => `/invitations/token/${segment(token)}`,
    accept: (token: string) => `/invitations/token/${segment(token)}/accept`,
    requestAccommodation: (token: string) => `/invitations/token/${segment(token)}/accommodation`,
    accommodation: (invitationId: number) => `/invitations/${invitationId}/accommodation`,
  },
  organisations: {
    me: '/organisations/me',
    profile: (organisationId: number) => `/organisations/${organisationId}`,
    users: (organisationId: number) => `/organisations/${organisationId}/users`,
    user: (organisationId: number, learnerId: number) =>
      `/organisations/${organisationId}/users/${learnerId}`,
    members: (organisationId: number) => `/organisations/${organisationId}/members`,
    audits: (organisationId: number) => `/organisations/${organisationId}/audits`,
    audit: (organisationId: number, auditId: number) =>
      `/organisations/${organisationId}/audits/${auditId}`,
    retest: (organisationId: number, auditId: number) =>
      `/organisations/${organisationId}/audits/${auditId}/retest`,
    deltas: (organisationId: number, auditId: number) =>
      `/organisations/${organisationId}/audits/${auditId}/deltas`,
    heatmap: (organisationId: number) => `/organisations/${organisationId}/heatmap`,
    targets: (organisationId: number) => `/organisations/${organisationId}/targets`,
    assessments: (organisationId: number) => `/organisations/${organisationId}/assessments`,
    assessment: (organisationId: number, assessmentId: number) =>
      `/organisations/${organisationId}/assessments/${assessmentId}`,
  },
  orgAssessments: {
    archive: (oid: number, aid: number) => `/organisations/${oid}/assessments/${aid}/archive`,
    restore: (oid: number, aid: number) => `/organisations/${oid}/assessments/${aid}/restore`,
    version: (oid: number, aid: number, vid: number) =>
      `/organisations/${oid}/assessments/${aid}/versions/${vid}`,
    settings: (oid: number, aid: number, vid: number) =>
      `/organisations/${oid}/assessments/${aid}/versions/${vid}/settings`,
    clone: (oid: number, aid: number, vid: number) =>
      `/organisations/${oid}/assessments/${aid}/versions/${vid}/clone`,
    generate: (oid: number, aid: number, vid: number) =>
      `/organisations/${oid}/assessments/${aid}/versions/${vid}/generate`,
    approve: (oid: number, aid: number, vid: number) =>
      `/organisations/${oid}/assessments/${aid}/versions/${vid}/approve`,
    publish: (oid: number, aid: number, vid: number) =>
      `/organisations/${oid}/assessments/${aid}/versions/${vid}/publish`,
    preview: (oid: number, aid: number, vid: number) =>
      `/organisations/${oid}/assessments/${aid}/versions/${vid}/preview`,
    questions: (oid: number, aid: number, vid: number) =>
      `/organisations/${oid}/assessments/${aid}/versions/${vid}/questions`,
    question: (oid: number, aid: number, vid: number, qid: number) =>
      `/organisations/${oid}/assessments/${aid}/versions/${vid}/questions/${qid}`,
    regenerate: (oid: number, aid: number, vid: number, qid: number) =>
      `/organisations/${oid}/assessments/${aid}/versions/${vid}/questions/${qid}/regenerate`,
    invitations: (oid: number, aid: number) =>
      `/organisations/${oid}/assessments/${aid}/invitations`,
    bulkInvitations: (oid: number, aid: number) =>
      `/organisations/${oid}/assessments/${aid}/invitations/bulk`,
    bulkJobs: (oid: number, aid: number) =>
      `/organisations/${oid}/assessments/${aid}/invitations/bulk-jobs`,
    batch: (oid: number, aid: number, batchId: number) =>
      `/organisations/${oid}/assessments/${aid}/invitation-batches/${batchId}`,
    candidates: (oid: number) => `/organisations/${oid}/candidate-invitations`,
    results: (oid: number, aid: number) => `/organisations/${oid}/assessments/${aid}/results`,
    resultsCsv: (oid: number, aid: number) =>
      `/organisations/${oid}/assessments/${aid}/results.csv`,
    result: (oid: number, aid: number, attemptId: number) =>
      `/organisations/${oid}/assessments/${aid}/results/${attemptId}`,
    aiReport: (oid: number, aid: number, attemptId: number) =>
      `/organisations/${oid}/assessments/${aid}/results/${attemptId}/ai-report`,
    integrityReview: (oid: number, aid: number, attemptId: number) =>
      `/organisations/${oid}/assessments/${aid}/results/${attemptId}/integrity-review`,
    reportReview: (oid: number, aid: number, attemptId: number) =>
      `/organisations/${oid}/assessments/${aid}/results/${attemptId}/report-review`,
    compare: (oid: number, aid: number) =>
      `/organisations/${oid}/assessments/${aid}/results/compare`,
  },
  assessmentAttempts: {
    detail: (attemptId: number) => `/assessment-attempts/${attemptId}`,
    answers: (attemptId: number) => `/assessment-attempts/${attemptId}/answers`,
    submit: (attemptId: number) => `/assessment-attempts/${attemptId}/submit`,
    integrityEvents: (attemptId: number) => `/assessment-attempts/${attemptId}/integrity-events`,
    sharing: (attemptId: number) => `/assessment-attempts/${attemptId}/sharing`,
    image: (attemptId: number) => `/assessment-attempts/${attemptId}/image.png`,
  },
  notifications: {
    list: '/notifications',
    seen: (notificationId: number) => `/notifications/${notificationId}/seen`,
  },
  roles: {
    list: '/roles',
    detail: (roleId: number) => `/roles/${roleId}`,
    titles: '/job-titles',
  },
} as const;
