import type { IconType } from 'react-icons';
import {
  LuChartColumn,
  LuClipboardCheck,
  LuFileCheck,
  LuGraduationCap,
  LuWallet,
  LuLayoutDashboard,
  LuLifeBuoy,
  LuListTodo,
  LuSettings,
  LuReceipt,
  LuShieldCheck,
  LuTag,
  LuTarget,
  LuUsers,
} from 'react-icons/lu';
import type { UserType } from '../../lib/user';

export interface NavEntry {
  readonly label: string;
  readonly path: string;
  readonly icon: IconType;
  readonly end?: boolean;
  // A feature flag (GET /features) the entry waits for; it stays hidden while the flag is off
  readonly feature?: string;
}

export interface UserNavigation {
  readonly main: readonly NavEntry[];
  readonly footer: readonly NavEntry[];
}

const DASHBOARD: NavEntry = { label: 'Dashboard', path: '/dashboard', icon: LuLayoutDashboard };
const CREDITS: NavEntry = { label: 'Credits', path: '/credits', icon: LuWallet };
const ASSESSMENTS: NavEntry = {
  label: 'Assessments',
  path: '/assessments',
  icon: LuFileCheck,
  feature: 'organisation_assessments',
};
const TASKS: NavEntry = { label: 'Tasks', path: '/tasks', icon: LuListTodo };

const FOOTER: readonly NavEntry[] = [
  { label: 'Support', path: '/support', icon: LuLifeBuoy },
  { label: 'Billing', path: '/billing', icon: LuReceipt },
  { label: 'Settings', path: '/settings', icon: LuSettings, end: true },
  { label: 'Privacy', path: '/settings/privacy', icon: LuShieldCheck },
];

export const NAV_BY_TYPE: Record<UserType, UserNavigation> = {
  beginner: {
    main: [DASHBOARD, { label: 'Assessment', path: '/assessment', icon: LuClipboardCheck }, TASKS],
    footer: FOOTER,
  },
  'self-test': {
    main: [
      DASHBOARD,
      { label: 'Skill tests', path: '/tests', icon: LuClipboardCheck },
      { label: 'Reports', path: '/reports', icon: LuChartColumn },
      { label: 'Learning', path: '/learning', icon: LuGraduationCap },
      CREDITS,
      TASKS,
    ],
    footer: FOOTER,
  },
  recruiter: {
    main: [
      DASHBOARD,
      { label: 'Candidates', path: '/candidates', icon: LuUsers },
      ASSESSMENTS,
      CREDITS,
      TASKS,
    ],
    footer: FOOTER,
  },
  organization: {
    main: [
      DASHBOARD,
      { label: 'Team', path: '/team', icon: LuUsers, end: true },
      { label: 'Capability heatmap', path: '/team/heatmap', icon: LuChartColumn },
      { label: 'Targets', path: '/team/targets', icon: LuTarget },
      { label: 'Users', path: '/users', icon: LuUsers },
      ASSESSMENTS,
      { label: 'Credits', path: '/organisation/billing', icon: LuWallet },
      { label: 'Plans', path: '/pricing', icon: LuTag },
      TASKS,
    ],
    footer: FOOTER,
  },
};
