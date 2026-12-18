import { useId, useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import { Outlet } from 'react-router-dom';
import {
  LuActivity,
  LuBuilding2,
  LuChartColumn,
  LuCreditCard,
  LuFlag,
  LuLayoutDashboard,
  LuLibrary,
  LuLogOut,
  LuMoon,
  LuPlugZap,
  LuScrollText,
  LuSlidersHorizontal,
  LuSun,
  LuUsers,
} from 'react-icons/lu';
import { API_ROUTES } from '@careerline/shared';
import { SideNav, type SideNavGroup } from '@careerline/ui/SideNav';
import { TopBar } from '@careerline/ui/TopBar';
import { adminKeys, adminQueries, apiPost } from '../lib/api';
import { queryClient } from '../lib/queryClient';
import { useTheme } from '../lib/theme';

const NAVIGATION: readonly SideNavGroup[] = [
  {
    label: 'Overview',
    items: [
      { to: '/dashboard', label: 'Dashboard', icon: <LuLayoutDashboard size={18} /> },
      { to: '/monitoring', label: 'Monitoring', icon: <LuActivity size={18} /> },
    ],
  },
  {
    label: 'Accounts',
    items: [
      { to: '/users', label: 'People', icon: <LuUsers size={18} /> },
      { to: '/organisations', label: 'Organisations', icon: <LuBuilding2 size={18} /> },
      { to: '/billing', label: 'Payments', icon: <LuCreditCard size={18} /> },
    ],
  },
  {
    label: 'Platform',
    items: [
      { to: '/feature-flags', label: 'Feature flags', icon: <LuFlag size={18} /> },
      { to: '/audit-log', label: 'Audit log', icon: <LuScrollText size={18} /> },
    ],
  },
  {
    label: 'AI',
    items: [
      { to: '/ai/settings', label: 'Settings', icon: <LuSlidersHorizontal size={18} /> },
      { to: '/ai/usage', label: 'Usage and budgets', icon: <LuChartColumn size={18} /> },
      { to: '/ai/providers', label: 'Providers', icon: <LuPlugZap size={18} /> },
    ],
  },
  {
    label: 'Assessments',
    items: [{ to: '/question-bank', label: 'Question bank', icon: <LuLibrary size={18} /> }],
  },
];

const ICON_BUTTON =
  'focus-ring inline-flex items-center gap-2 rounded-lg px-3 py-2 text-[14px] font-medium text-fg hover:bg-surface-muted';

export const AdminLayout = () => {
  const navId = useId();
  const [menuOpen, setMenuOpen] = useState(false);
  const { theme, toggle } = useTheme();
  const { data: admin } = useQuery(adminQueries.me());
  const signOut = useMutation({
    mutationFn: () => apiPost(API_ROUTES.admin.logout),
    // Signed out either way: a session that already ended is just as signed out. The guard
    // watches the admin query, so it stays; every other answer is dropped with the session.
    onSettled: () => {
      queryClient.setQueryData(adminKeys.me, null);
      queryClient.removeQueries({ predicate: (query) => query.queryKey[1] !== adminKeys.me[1] });
    },
  });

  return (
    <div className="flex min-h-dvh flex-col bg-surface text-fg">
      <TopBar
        title="CareerLine Admin"
        onMenuClick={() => setMenuOpen((open) => !open)}
        menuExpanded={menuOpen}
        menuControls={navId}
        actions={
          <>
            <button
              type="button"
              onClick={toggle}
              className={ICON_BUTTON}
              aria-label={theme === 'dark' ? 'Use the light theme' : 'Use the dark theme'}
            >
              {theme === 'dark' ? (
                <LuSun size={18} aria-hidden />
              ) : (
                <LuMoon size={18} aria-hidden />
              )}
            </button>
            <span className="hidden text-[14px] text-fg-muted sm:inline">{admin?.email}</span>
            <button
              type="button"
              onClick={() => signOut.mutate()}
              disabled={signOut.isPending}
              className={ICON_BUTTON}
            >
              <LuLogOut size={18} aria-hidden />
              Sign out
            </button>
          </>
        }
      />
      <div className="flex flex-1">
        <aside
          id={navId}
          className={`${menuOpen ? 'block' : 'hidden'} fixed inset-x-0 top-14 bottom-0 z-10 border-r border-line bg-surface p-3 lg:static lg:block lg:w-60 lg:shrink-0`}
        >
          <SideNav label="Admin" groups={NAVIGATION} onNavigate={() => setMenuOpen(false)} />
        </aside>
        <main className="min-w-0 flex-1 px-5 py-8 sm:px-8">
          <Outlet />
        </main>
      </div>
    </div>
  );
};
