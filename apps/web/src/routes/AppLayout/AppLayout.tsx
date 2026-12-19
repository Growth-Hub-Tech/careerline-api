import { Suspense } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Outlet } from 'react-router-dom';
import { PageLoader } from '@careerline/ui/Loader';
import { AppShell } from '../../components/AppShell';
import { NAV_BY_TYPE } from '../../components/AppShell/navigation';
import { featureQueries } from '../../lib/api/queries';
import { USER_TYPE_LABELS, useCurrentUser, useSignOut } from '../../lib/user';
import { NotificationsBell } from '../../components/NotificationsBell';

export const AppLayout = () => {
  const { name, userType } = useCurrentUser();
  const signOut = useSignOut();
  const { data: flags } = useQuery(featureQueries.all());
  const navigation = NAV_BY_TYPE[userType];
  const shown = navigation.main.filter(
    (entry) => !entry.feature || flags?.features[entry.feature] === true,
  );

  return (
    <AppShell
      user={{ name, role: USER_TYPE_LABELS[userType] }}
      navigation={{ ...navigation, main: shown }}
      onSignOut={signOut}
      notifications={<NotificationsBell />}
    >
      <Suspense fallback={<PageLoader title="Loading" className="flex-1" />}>
        <Outlet />
      </Suspense>
    </AppShell>
  );
};
