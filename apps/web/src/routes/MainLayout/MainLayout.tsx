import { Suspense } from 'react';
import { Outlet, useLocation } from 'react-router-dom';
import { PageLoader } from '@careerline/ui/Loader';
import { SiteFooter } from '@careerline/ui/SiteFooter';
import { SiteHeader } from '@careerline/ui/SiteHeader';
import { MAIN_ID, SkipLink } from '@careerline/ui/SkipLink';
import { useUser } from '../../lib/user';

// The website's public pages (pricing) share the landing site's header and footer
export const MainLayout = () => {
  const { pathname } = useLocation();
  const user = useUser();

  return (
    <div>
      <SkipLink />
      <SiteHeader currentPath={pathname} signedIn={Boolean(user)} />
      <main id={MAIN_ID} tabIndex={-1} className="focus:outline-none">
        <Suspense fallback={<PageLoader title="Loading" />}>
          <Outlet />
        </Suspense>
      </main>
      <SiteFooter />
    </div>
  );
};
