import { USER_TYPES, type UserType } from '../lib/user';

const EVERYONE: readonly UserType[] = USER_TYPES;
const BEGINNERS: readonly UserType[] = ['beginner'];
const PROFESSIONALS: readonly UserType[] = ['self-test'];
const RECRUITERS: readonly UserType[] = ['recruiter'];
const ORGANIZATIONS: readonly UserType[] = ['organization'];
const HIRING: readonly UserType[] = ['recruiter', 'organization'];

export const PAGE_ACCESS: Readonly<Partial<Record<string, readonly UserType[]>>> = {
  '/dashboard': EVERYONE,
  '/tasks': EVERYONE,
  '/support': EVERYONE,
  '/settings': EVERYONE,
  '/assessment/start': BEGINNERS,
  '/assessment': BEGINNERS,
  '/assessment/processing': BEGINNERS,
  '/assessment/results': BEGINNERS,
  '/programmes/:programmeId': BEGINNERS,
  '/tests': PROFESSIONALS,
  '/tests/:testId': PROFESSIONALS,
  '/tests/:testId/attempt': EVERYONE,
  '/reports': PROFESSIONALS,
  '/reports/:reportId': PROFESSIONALS,
  '/candidates': RECRUITERS,
  '/candidates/:candidateId': RECRUITERS,
  '/team': ORGANIZATIONS,
  '/team/import': ORGANIZATIONS,
  '/team/heatmap': ORGANIZATIONS,
  '/team/audits/new': ORGANIZATIONS,
  '/team/audits/:auditId': ORGANIZATIONS,
  '/team/members/:memberId': ORGANIZATIONS,
  '/team/targets': ORGANIZATIONS,
  '/users': ORGANIZATIONS,
  '/assessments': HIRING,
};

export const accessFor = (path: string): readonly UserType[] => PAGE_ACCESS[path] ?? EVERYONE;
