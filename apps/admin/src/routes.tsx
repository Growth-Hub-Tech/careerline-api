import { Navigate, type RouteObject } from 'react-router-dom';
import { AdminLayout } from './components/AdminLayout';
import { CHANGE_PASSWORD_PATH, RequireAdmin } from './components/RequireAdmin';
import { AiProviders } from './pages/AiProviders';
import { AiSettings } from './pages/AiSettings';
import { AiUsage } from './pages/AiUsage';
import { AuditLog } from './pages/AuditLog';
import { ChangePassword } from './pages/ChangePassword';
import { Dashboard } from './pages/Dashboard';
import { FeatureFlags } from './pages/FeatureFlags';
import { Monitoring } from './pages/Monitoring';
import { NotFound } from './pages/NotFound';
import { OrganisationDetail } from './pages/OrganisationDetail';
import { Organisations } from './pages/Organisations';
import { Payments } from './pages/Payments';
import { QuestionBank } from './pages/QuestionBank';
import { QuestionDetail } from './pages/QuestionDetail';
import { SignIn } from './pages/SignIn';
import { UserDetail } from './pages/UserDetail';
import { Users } from './pages/Users';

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
          { index: true, element: <Navigate to="/dashboard" replace /> },
          { path: '/dashboard', element: <Dashboard /> },
          { path: '/monitoring', element: <Monitoring /> },
          { path: '/users', element: <Users /> },
          { path: '/users/:learnerId', element: <UserDetail /> },
          { path: '/organisations', element: <Organisations /> },
          { path: '/organisations/:organisationId', element: <OrganisationDetail /> },
          { path: '/billing', element: <Payments /> },
          { path: '/feature-flags', element: <FeatureFlags /> },
          { path: '/audit-log', element: <AuditLog /> },
          { path: '/ai/settings', element: <AiSettings /> },
          { path: '/ai/usage', element: <AiUsage /> },
          { path: '/ai/providers', element: <AiProviders /> },
          { path: '/question-bank', element: <QuestionBank /> },
          { path: '/question-bank/:questionId', element: <QuestionDetail /> },
          { path: '*', element: <NotFound /> },
        ],
      },
    ],
  },
];
