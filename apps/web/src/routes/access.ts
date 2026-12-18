import { AUTH_PATHS } from '../components/Auth/roles';
import { ORGANISATION_USER_TYPES, USER_TYPES, type UserType } from '../lib/user';

// Who may open each page. Every page is in exactly one area (routes.test.tsx fails on a page
// that isn't), and the API enforces the same areas on its own: these checks only spare people
// screens they can't use.
//
// - Public: anyone, signed in or not.
// - Signed out: a signed-in user is sent on to their dashboard.
// - Signed in: PAGE_ACCESS lists the user types. Individual pages are for individual accounts
//   (beginner, self-test) and organisation pages for organisation members (recruiter,
//   organization); the rest are for any account.

export const PUBLIC_PATHS: readonly string[] = [
  '/pricing',
  '/no-access',
  '/invitations/:token',
  '/verify/:resultNumber',
  '*',
];

export const SIGNED_OUT_PATHS: readonly string[] = [
  AUTH_PATHS.signIn,
  AUTH_PATHS.signUp,
  AUTH_PATHS.forgotPassword,
  AUTH_PATHS.completeProfile,
];

const ANY_ACCOUNT: readonly UserType[] = USER_TYPES;
const BEGINNERS: readonly UserType[] = ['beginner'];
const PROFESSIONALS: readonly UserType[] = ['self-test'];
const RECRUITERS: readonly UserType[] = ['recruiter'];
const ORGANIZATIONS: readonly UserType[] = ['organization'];

export const PAGE_ACCESS: Readonly<Record<string, readonly UserType[]>> = {
  // Any signed-in account
  '/dashboard': ANY_ACCOUNT,
  [AUTH_PATHS.getStarted]: ANY_ACCOUNT,
  '/tasks': ANY_ACCOUNT,
  '/support': ANY_ACCOUNT,
  '/settings': ANY_ACCOUNT,
  '/settings/privacy': ANY_ACCOUNT,
  '/billing': ANY_ACCOUNT,
  '/billing/invoices/:reference': ANY_ACCOUNT,
  '/credits': ANY_ACCOUNT,
  '/payments/callback': ANY_ACCOUNT,
  // Anyone sent a test or an organisation's assessment takes it (the API checks it is theirs)
  '/tests/:testId/attempt': ANY_ACCOUNT,
  '/attempts/:attemptId/review': ANY_ACCOUNT,
  '/assessment-attempts/:attemptId': ANY_ACCOUNT,

  // Individual accounts
  '/assessment/start': BEGINNERS,
  '/assessment': BEGINNERS,
  '/assessment/processing': BEGINNERS,
  '/assessment/results': BEGINNERS,
  '/programmes/:programmeId': BEGINNERS,
  '/tests': PROFESSIONALS,
  '/tests/:testId': PROFESSIONALS,
  '/reports': PROFESSIONALS,
  '/reports/:reportId': PROFESSIONALS,
  '/learning': PROFESSIONALS,
  '/learning/:pathId': PROFESSIONALS,

  // Organisation members
  '/candidates': RECRUITERS,
  '/candidates/:candidateId': RECRUITERS,
  '/team': ORGANIZATIONS,
  '/team/import': ORGANIZATIONS,
  '/team/heatmap': ORGANIZATIONS,
  '/team/summary': ORGANIZATIONS,
  '/team/audits/new': ORGANIZATIONS,
  '/team/audits/:auditId': ORGANIZATIONS,
  '/team/members/:memberId': ORGANIZATIONS,
  '/team/targets': ORGANIZATIONS,
  '/users': ORGANIZATIONS,
  '/organisation/billing': ORGANIZATIONS,
  '/assessments': ORGANISATION_USER_TYPES,
  '/assessments/new': ORGANISATION_USER_TYPES,
  '/assessments/candidates': ORGANISATION_USER_TYPES,
  '/assessments/:assessmentId': ORGANISATION_USER_TYPES,
  '/assessments/:assessmentId/results/:attemptId': ORGANISATION_USER_TYPES,
  '/assessments/:assessmentId/compare': ORGANISATION_USER_TYPES,
};

// The user types that may open a page. A public page is open to all; a page in no area to nobody.
export const accessFor = (path: string): readonly UserType[] =>
  PAGE_ACCESS[path] ?? (PUBLIC_PATHS.includes(path) ? USER_TYPES : []);
