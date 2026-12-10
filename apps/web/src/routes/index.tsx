import type { RouteObject } from 'react-router-dom';
import { MainLayout } from './MainLayout/MainLayout.tsx';
import { NoFooterLayout } from './NoFooterLayout/NoFooterLayout.tsx';
import { AppLayout } from './AppLayout/AppLayout.tsx';
import { TestFrame } from './TestFrame/TestFrame.tsx';
import { guard } from './guards/guard.tsx';
import { RequireAccess } from './guards/RequireAccess.tsx';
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
  Reports,
  Report,
} from './lazyPages';
import { NotFound } from '../components/NotFound/NotFound.tsx';
import { NoAccess } from '../components/NoAccess';
import { authRoutes } from '../authRoutes';
import { organisationRoutes } from '../features/organisation';
import { assessmentAttemptRoutes, verifyRoutes } from '../features/assessments';

export const getRoutes = (): RouteObject[] => [
  {
    element: <SessionRoot />,
    children: [
      {
        element: <MainLayout />,
        children: [{ path: '/pricing', element: <Pricing /> }],
      },
      ...authRoutes,
      {
        element: <RequireAccess />,
        children: [
          {
            element: <AppLayout />,
            children: [
              { path: '/dashboard', element: <Dashboard /> },
              { path: '/credits', element: <Credits /> },
              { path: '/billing', element: <Billing /> },
              { path: '/settings', element: <Settings /> },
              { path: '/support', element: <Support /> },
              { path: '/payments/callback', element: <PaymentCheck /> },
              { path: '/settings/privacy', element: <PrivacyCentre /> },
              guard(accessFor('/tests'), [{ path: '/tests', element: <SkillTests /> }]),
              guard(accessFor('/reports'), [
                { path: '/reports', element: <Reports /> },
                { path: '/reports/:reportId', element: <Report /> },
              ]),
              ...organisationRoutes,
              { path: '/tasks', element: <Tasks /> },
              { path: '/attempts/:attemptId/review', element: <AttemptReview /> },
            ],
          },
          {
            element: <TestFrame />,
            children: [
              guard(accessFor('/tests/:testId'), [
                { path: '/tests/:testId', element: <TestStart /> },
              ]),
              guard(accessFor('/tests/:testId/attempt'), [
                { path: '/tests/:testId/attempt', element: <TestAttempt /> },
              ]),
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
