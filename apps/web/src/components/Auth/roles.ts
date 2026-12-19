import type { IconType } from 'react-icons';
import { LuBadgeCheck, LuCompass, LuPuzzle, LuSearchCheck } from 'react-icons/lu';
import type { UserType } from '../../lib/user';

interface Role {
  readonly key: UserType;
  readonly title: string;
  readonly description: string;
  readonly icon: IconType;
  readonly iconClass: string;
}

interface IndividualRole extends Role {
  /** Where Continue on the role picker goes. */
  readonly nextPath: string;
}

/** What an individual account chooses between on Get started. */
export const ROLES: readonly IndividualRole[] = [
  {
    key: 'beginner',
    title: 'Discover your career path',
    description: 'Take a short assessment and get a ranked list of tech paths that fit you.',
    icon: LuCompass,
    iconClass: 'bg-terracotta-100 text-terracotta-800',
    nextPath: '/dashboard',
  },
  {
    key: 'self-test',
    title: 'Test your skills',
    description: 'Take a skill test on your own and download a shareable report.',
    icon: LuPuzzle,
    iconClass: 'bg-amber-100 text-amber-800',
    nextPath: '/tests',
  },
];

/** Shown on Get started too, but they need an organisation account (created at sign-up). */
export const ORGANISATION_ROLES: readonly Role[] = [
  {
    key: 'recruiter',
    title: 'Validate talent',
    description: "Verify a candidate's real skill level before you make an offer.",
    icon: LuSearchCheck,
    iconClass: 'bg-indigo-100 text-indigo-900',
  },
  {
    key: 'organization',
    title: 'Audit your team',
    description: 'Test your staff against the Global Standard for their roles and titles.',
    icon: LuBadgeCheck,
    iconClass: 'bg-teal-100 text-teal-800',
  },
];

/** Sign-up flow: signUp → completeProfile (registers and signs in) → getStarted. */
export const AUTH_PATHS = {
  signIn: '/sign-in',
  forgotPassword: '/forgot-password',
  signUp: '/sign-up',
  completeProfile: '/complete-profile',
  getStarted: '/get-started',
} as const;
