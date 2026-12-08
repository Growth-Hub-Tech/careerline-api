import { Outlet } from 'react-router-dom';
import { AuthHeader } from '../../components/Auth';
import { MAIN_ID, SkipLink } from '../../components/SkipLink';

export const TestFrame = () => (
  <div className="flex min-h-dvh flex-col bg-indigo-200">
    <SkipLink />
    <AuthHeader />

    <main
      id={MAIN_ID}
      tabIndex={-1}
      className="flex flex-1 flex-col px-5 py-7 focus:outline-none sm:px-8 lg:px-20"
    >
      <Outlet />
    </main>
  </div>
);
