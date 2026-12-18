import { lazy } from 'react';
import type { RouteObject } from 'react-router-dom';
import { accessFor } from '../../routes/access';
import { guard } from '../../routes/guards/guard';
import { Users } from './pages/Users';

const Candidates = lazy(() =>
  import('./pages/Candidates').then((page) => ({ default: page.Candidates })),
);
const CandidateReport = lazy(() =>
  import('./pages/CandidateReport').then((page) => ({ default: page.CandidateReport })),
);
const TeamAudits = lazy(() =>
  import('./pages/TeamAudits').then((page) => ({ default: page.TeamAudits })),
);
const StaffUpload = lazy(() =>
  import('./pages/StaffUpload').then((page) => ({ default: page.StaffUpload })),
);
const StartAudit = lazy(() =>
  import('./pages/StartAudit').then((page) => ({ default: page.StartAudit })),
);
const AuditProgress = lazy(() =>
  import('./pages/AuditProgress').then((page) => ({ default: page.AuditProgress })),
);
const TeamHeatmap = lazy(() =>
  import('./pages/TeamHeatmap').then((page) => ({ default: page.TeamHeatmap })),
);
const TeamSummary = lazy(() =>
  import('./pages/TeamSummary').then((page) => ({ default: page.TeamSummary })),
);
const EmployeeReport = lazy(() =>
  import('./pages/EmployeeReport').then((page) => ({ default: page.EmployeeReport })),
);
const Assessments = lazy(() =>
  import('./pages/Assessments').then((page) => ({ default: page.Assessments })),
);
const AssessmentNew = lazy(() =>
  import('./pages/AssessmentNew').then((page) => ({ default: page.AssessmentNew })),
);
const AssessmentDetail = lazy(() =>
  import('./pages/AssessmentDetail').then((page) => ({ default: page.AssessmentDetail })),
);
const AssessmentCandidates = lazy(() =>
  import('./pages/AssessmentCandidates').then((page) => ({ default: page.AssessmentCandidates })),
);
const AssessmentResult = lazy(() =>
  import('./pages/AssessmentResult').then((page) => ({ default: page.AssessmentResult })),
);
const AssessmentCompare = lazy(() =>
  import('./pages/AssessmentCompare').then((page) => ({ default: page.AssessmentCompare })),
);
const OrganisationBilling = lazy(() =>
  import('./pages/OrganisationBilling').then((page) => ({ default: page.OrganisationBilling })),
);
const CompanyTargets = lazy(() =>
  import('./pages/CompanyTargets').then((page) => ({ default: page.CompanyTargets })),
);

// Every organisation screen (recruiting, the team audit, the organisation's accounts), mounted
// inside the signed-in app layout by routes/index.tsx
export const organisationRoutes: RouteObject[] = [
  guard(accessFor('/candidates'), [
    { path: '/candidates', element: <Candidates /> },
    { path: '/candidates/:candidateId', element: <CandidateReport /> },
  ]),
  guard(accessFor('/team'), [
    { path: '/team', element: <TeamAudits /> },
    { path: '/team/import', element: <StaffUpload /> },
    { path: '/team/audits/new', element: <StartAudit /> },
    { path: '/team/heatmap', element: <TeamHeatmap /> },
    { path: '/team/summary', element: <TeamSummary /> },
    { path: '/team/members/:memberId', element: <EmployeeReport /> },
    { path: '/team/targets', element: <CompanyTargets /> },
    { path: '/team/audits/:auditId', element: <AuditProgress /> },
  ]),
  guard(accessFor('/users'), [{ path: '/users', element: <Users /> }]),
  guard(accessFor('/organisation/billing'), [
    { path: '/organisation/billing', element: <OrganisationBilling /> },
  ]),
  guard(accessFor('/assessments'), [
    { path: '/assessments', element: <Assessments /> },
    { path: '/assessments/new', element: <AssessmentNew /> },
    { path: '/assessments/candidates', element: <AssessmentCandidates /> },
    { path: '/assessments/:assessmentId', element: <AssessmentDetail /> },
    { path: '/assessments/:assessmentId/results/:attemptId', element: <AssessmentResult /> },
    { path: '/assessments/:assessmentId/compare', element: <AssessmentCompare /> },
  ]),
];
