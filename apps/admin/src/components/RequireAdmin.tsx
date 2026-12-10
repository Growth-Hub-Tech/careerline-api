import { useQuery } from '@tanstack/react-query';
import { Navigate, Outlet, useLocation } from 'react-router-dom';
import { PageLoader } from '@careerline/ui/Loader';
import { LoadFailed } from '@careerline/ui/PageState';
import { adminQueries } from '../lib/api';

export const CHANGE_PASSWORD_PATH = '/change-password';

// Every admin page: a signed-in admin, who has replaced the temporary password. The API refuses
// the same requests on its own; this only sends the browser to the right screen.
export const RequireAdmin = () => {
  const location = useLocation();
  const me = useQuery(adminQueries.me());

  if (me.isError) {
    return <LoadFailed error={me.error} onRetry={() => void me.refetch()} className="m-8" />;
  }
  if (me.data === undefined) return <PageLoader title="Loading" fullScreen />;
  if (me.data === null) {
    return <Navigate to="/sign-in" replace state={{ from: location.pathname }} />;
  }
  if (me.data.must_change_password && location.pathname !== CHANGE_PASSWORD_PATH) {
    return <Navigate to={CHANGE_PASSWORD_PATH} replace />;
  }
  return <Outlet />;
};
