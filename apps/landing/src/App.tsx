import { SiteFooter } from '@careerline/ui/SiteFooter';
import { SiteHeader } from '@careerline/ui/SiteHeader';
import { MAIN_ID, SkipLink } from '@careerline/ui/SkipLink';
import type { LandingPage } from './pages';
import { useSignedIn } from './signedIn';

export const App = ({ page }: { readonly page: LandingPage }) => {
  const signedIn = useSignedIn();

  return (
    <div>
      <SkipLink />
      <SiteHeader currentPath={page.path} signedIn={signedIn} />
      <main id={MAIN_ID} tabIndex={-1} className="focus:outline-none">
        {page.render()}
      </main>
      <SiteFooter />
    </div>
  );
};
