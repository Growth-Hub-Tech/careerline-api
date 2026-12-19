import type { RouteObject } from 'react-router-dom';
import { MainLayout } from './MainLayout/MainLayout.tsx';
import { NoFooterLayout } from './NoFooterLayout/NoFooterLayout.tsx';
import { AppLayout } from './AppLayout/AppLayout.tsx';
import { TestFrame } from './TestFrame/TestFrame.tsx';
import { guard } from './guards/guard.tsx';
import { RequireAccess } from './guards/RequireAccess.tsx';
import { RedirectSignedIn } from './guards/RedirectSignedIn.tsx';
import { SessionRoot } from './SessionRoot.tsx';
import { accessFor } from './access';
import {
  Dashboard,
  Assessment,
  AssessmentStart,
  AssessmentProcessing,
  AssessmentResults,
  Programme,
  SkillTests,
  TestStart,
  TestAttempt,
  Invitation,
  Settings,
  Support,
  Tasks,
  AttemptReview,
} from '../pages';
import {
  Pricing,
  Credits,
  PaymentCheck,
  PrivacyCentre,
  Billing,
  Invoice,
  Reports,
  Report,
} from './lazyPages';
import { NotFound } from '../components/NotFound/NotFound.tsx';
import { NoAccess } from '../components/NoAccess';
import { authRoutes } from '../authRoutes';
import { AUTH_PATHS } from '../components/Auth/roles';
import { GetStarted } from '../components/GetStarted';
import { organisationRoutes } from '../features/organisation';
import { assessmentAttemptRoutes, verifyRoutes } from '../features/assessments';
import { learningRoutes } from '../features/learning';

// The four areas (routes/access.ts says who may open each page; the API enforces the same itself):
// public pages, signed-out pages, and signed-in pages for any account, individual accounts or
// organisation members. The landing pages are a site of their own (apps/landing).
export const getRoutes = (): RouteObject[] => [
  {
    element: <SessionRoot />,
    children: [
      // Public
      {
        element: <MainLayout />,
        children: [{ path: '/pricing', element: <Pricing /> }],
      },
      // Signed out only
      { element: <RedirectSignedIn />, children: authRoutes },
      // Signed in
      {
        element: <RequireAccess />,
        children: [
          { path: AUTH_PATHS.getStarted, element: <GetStarted /> },
          {
            element: <AppLayout />,
            children: [
              // Any account
              { path: '/dashboard', element: <Dashboard /> },
              { path: '/credits', element: <Credits /> },
              { path: '/billing', element: <Billing /> },
              { path: '/billing/invoices/:reference', element: <Invoice /> },
              { path: '/settings', element: <Settings /> },
              { path: '/support', element: <Support /> },
              { path: '/payments/callback', element: <PaymentCheck /> },
              { path: '/settings/privacy', element: <PrivacyCentre /> },
              { path: '/tasks', element: <Tasks /> },
              { path: '/attempts/:attemptId/review', element: <AttemptReview /> },
              // Individual accounts
              guard(accessFor('/tests'), [{ path: '/tests', element: <SkillTests /> }]),
              guard(accessFor('/reports'), [
                { path: '/reports', element: <Reports /> },
                { path: '/reports/:reportId', element: <Report /> },
              ]),
              ...learningRoutes,
              // Organisation members
              ...organisationRoutes,
            ],
          },
          {
            element: <TestFrame />,
            children: [
              guard(accessFor('/tests/:testId'), [
                { path: '/tests/:testId', element: <TestStart /> },
              ]),
              { path: '/tests/:testId/attempt', element: <TestAttempt /> },
              ...assessmentAttemptRoutes,
            ],
          },
          guard(accessFor('/assessment'), [
            { path: '/assessment/start', element: <AssessmentStart /> },
            { path: '/assessment', element: <Assessment /> },
            { path: '/assessment/processing', element: <AssessmentProcessing /> },
            { path: '/assessment/results', element: <AssessmentResults /> },
            { path: '/programmes/:programmeId', element: <Programme /> },
          ]),
        ],
      },
      // Public
      {
        element: <NoFooterLayout />,
        children: [
          { path: '/no-access', element: <NoAccess /> },
          { path: '/invitations/:token', element: <Invitation /> },
          ...verifyRoutes,
          { path: '*', element: <NotFound /> },
        ],
      },
    ],
  },
];
