import { Outlet, useLocation } from 'react-router-dom';
import { SiteHeader } from '@careerline/ui/SiteHeader';
import { MAIN_ID, SkipLink } from '@careerline/ui/SkipLink';
import { useUser } from '../../lib/user';

export const NoFooterLayout = () => {
  const { pathname } = useLocation();
  const user = useUser();

  return (
    <div className="flex min-h-screen flex-col">
      <SkipLink />
      <SiteHeader currentPath={pathname} signedIn={Boolean(user)} />
      <main id={MAIN_ID} tabIndex={-1} className="flex flex-1 flex-col focus:outline-none">
        <Outlet />
      </main>
    </div>
  );
};
