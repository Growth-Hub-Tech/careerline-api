import type { RouteObject } from 'react-router-dom';
import { CompleteProfile } from './components/CompleteProfile';
import { ResetPassword } from './components/ResetPassword';
import { SignIn } from './components/SignIn';
import { SignUp } from './components/SignUp';

// Signed-out pages: routes/index.tsx sends a signed-in user on from them
export const authRoutes: RouteObject[] = [
  { path: '/sign-in', element: <SignIn /> },
  { path: '/forgot-password', element: <ResetPassword /> },
  { path: '/sign-up', element: <SignUp /> },
  { path: '/complete-profile', element: <CompleteProfile /> },
];
