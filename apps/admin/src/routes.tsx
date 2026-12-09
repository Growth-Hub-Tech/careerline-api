import { Navigate, type RouteObject } from 'react-router-dom';
import { AdminLayout } from './components/AdminLayout';
import { CHANGE_PASSWORD_PATH, RequireAdmin } from './components/RequireAdmin';
import { AuditLog } from './pages/AuditLog';
import { ChangePassword } from './pages/ChangePassword';
import { FeatureFlags } from './pages/FeatureFlags';
import { NotFound } from './pages/NotFound';
import { SignIn } from './pages/SignIn';

// The areas that exist so far; AI settings and the question bank are added with their APIs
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
          { path: '*', element: <NotFound /> },
        ],
      },
    ],
  },
];
