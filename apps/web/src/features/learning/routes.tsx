import { lazy } from 'react';
import type { RouteObject } from 'react-router-dom';
import { accessFor } from '../../routes/access';
import { guard } from '../../routes/guards/guard';

const LearningPaths = lazy(() =>
  import('./pages/LearningPaths').then((page) => ({ default: page.LearningPaths })),
);
const LearningPathDetail = lazy(() =>
  import('./pages/LearningPathDetail').then((page) => ({ default: page.LearningPathDetail })),
);

// A learner's learning paths (individual accounts that take skill tests)
export const learningRoutes: RouteObject[] = [
  guard(accessFor('/learning'), [
    { path: '/learning', element: <LearningPaths /> },
    { path: '/learning/:pathId', element: <LearningPathDetail /> },
  ]),
];
