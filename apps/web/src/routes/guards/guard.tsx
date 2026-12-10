import type { RouteObject } from 'react-router-dom';
import type { UserType } from '../../lib/user';
import { RequireAccess } from './RequireAccess.tsx';

// Routes only these user types may open (others go to /no-access or sign-in)
export const guard = (allow: readonly UserType[], children: RouteObject[]): RouteObject => ({
  element: <RequireAccess allow={allow} />,
  children,
});
