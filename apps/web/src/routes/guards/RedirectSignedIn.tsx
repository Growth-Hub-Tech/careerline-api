import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { userNeedsType, useUser, type User } from '../../lib/user';
import { AUTH_PATHS } from '../../components/Auth/roles';

interface From {
  readonly pathname: string;
  readonly search?: string;
  readonly hash?: string;
}

const HOME_PATH = '/dashboard';

// Where a signed-in user goes from a signed-out page: Get started if they still have to choose a
// type, else back to the page that sent them to sign in (only a path on this site), else home
const destinationFor = (user: User, from: From | undefined): string => {
  if (userNeedsType(user)) return AUTH_PATHS.getStarted;
  if (from?.pathname.startsWith('/') && !from.pathname.startsWith('//')) {
    return `${from.pathname}${from.search ?? ''}${from.hash ?? ''}`;
  }
  return HOME_PATH;
};

// Pages for signed-out visitors only (sign-in, sign-up, ...). Signing in on one of them also lands
// here: the user is set, and this sends them on.
export const RedirectSignedIn = () => {
  const user = useUser();
  const location = useLocation() as { state: { from?: From } | null };

  if (user) {
    return <Navigate to={destinationFor(user, location.state?.from)} replace />;
  }

  return <Outlet />;
};
