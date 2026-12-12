import { Navigate, type RouteObject } from 'react-router-dom';
import { AdminLayout } from './components/AdminLayout';
import { CHANGE_PASSWORD_PATH, RequireAdmin } from './components/RequireAdmin';
import { AiProviders } from './pages/AiProviders';
import { AiSettings } from './pages/AiSettings';
import { AiUsage } from './pages/AiUsage';
import { AuditLog } from './pages/AuditLog';
import { ChangePassword } from './pages/ChangePassword';
import { FeatureFlags } from './pages/FeatureFlags';
import { NotFound } from './pages/NotFound';
import { QuestionBank } from './pages/QuestionBank';
import { QuestionDetail } from './pages/QuestionDetail';
import { SignIn } from './pages/SignIn';

// The admin area's pages
export const routes: RouteObject[] = [
  { path: '/sign-in', element: <SignIn /> },
  {
    element: <RequireAdmin />,
    children: [
      { path: CHANGE_PASSWORD_PATH, element: <ChangePassword /> },
      {
        element: <AdminLayout />,
        children: [
          { index: true, element: <Navigate to="/feature-flags" replace /> },
          { path: '/feature-flags', element: <FeatureFlags /> },
          { path: '/audit-log', element: <AuditLog /> },
          { path: '/ai/providers', element: <AiProviders /> },
          { path: '/ai/settings', element: <AiSettings /> },
          { path: '/ai/usage', element: <AiUsage /> },
          { path: '/question-bank', element: <QuestionBank /> },
          { path: '/question-bank/:questionId', element: <QuestionDetail /> },
          { path: '*', element: <NotFound /> },
        ],
      },
    ],
  },
];
