import { lazy, Suspense, type ReactNode } from 'react';
import { PageLoader } from '@careerline/ui/Loader';
import type { RouteObject } from 'react-router-dom';

const TakeAssessment = lazy(() =>
  import('./pages/TakeAssessment').then((page) => ({ default: page.TakeAssessment })),
);
const VerifyResult = lazy(() =>
  import('./pages/VerifyResult').then((page) => ({ default: page.VerifyResult })),
);

// These layouts have no loading boundary of their own
const loading = (page: ReactNode) => (
  <Suspense fallback={<PageLoader title="Loading" className="flex-1" />}>{page}</Suspense>
);

// Taking an organisation assessment: any signed-in account (the API checks it is theirs)
export const assessmentAttemptRoutes: RouteObject[] = [
  {
    path: '/assessment-attempts/:attemptId',
    element: loading(<TakeAssessment />),
  },
];

// Public: checking a shared result
export const verifyRoutes: RouteObject[] = [
  {
    path: '/verify/:resultNumber',
    element: loading(<VerifyResult />),
  },
];
