import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { LuCompass, LuPuzzle, LuThumbsUp } from 'react-icons/lu';
import heroImage from '../assets/beginner-hero.webp';
import { Alert } from '@careerline/ui/Alert';
import { CreditsStrip } from '../components/CreditsStrip';
import { LINK_CLASS, PRIMARY_ACTION, SECONDARY_ACTION } from '@careerline/ui/Button';
import { OnboardingChecklist, recruiterQueries } from '../features/organisation';
import { useAccount } from '../lib/api/queries';
import { invitationTasks } from '../lib/tasks/buildTasks';
import { accountCan, useCurrentUser, type UserType } from '../lib/user';
import { firstNameOf } from '@careerline/shared';

const FEATURES = [
  {
    title: 'Your Top 3 Strengths',
    description:
      'CareerLine AI helps discover what you naturally excel at through quick AI analysis.',
    icon: LuPuzzle,
  },
  {
    title: 'Roles That Match You',
    description:
      'Get tech role recommendations tailored to match your interests, passion and style.',
    icon: LuThumbsUp,
  },
  {
    title: 'Explore Your Path',
    description:
      'Start your learning journey with any of our recommended tech courses, complete with learning resources and career insights.',
    icon: LuCompass,
  },
] as const;

interface AreaLink {
  readonly label: string;
  readonly to: string;
}

interface Area {
  readonly title: string;
  readonly description: string;
  readonly links: readonly AreaLink[];
}

const AREAS: Record<Exclude<UserType, 'beginner'>, Area> = {
  'self-test': {
    title: 'Test your skills',
    description:
      'Choose a skill, answer one question at a time and get a scored report with your strengths and weaknesses.',
    links: [
      { label: 'Choose a test', to: '/tests' },
      { label: 'View your reports', to: '/reports' },
    ],
  },
  recruiter: {
    title: 'Validate talent',
    description:
      'Send a role-specific test to a candidate and see their real skill level before you make an offer.',
    links: [{ label: 'Go to candidates', to: '/candidates' }],
  },
  organization: {
    title: 'Audit your team',
    description:
      'See how your team measures up against the Global Standard for their roles and titles.',
    links: [{ label: 'Go to your team', to: '/team' }],
  },
};

const BeginnerHome = () => (
  <>
    <div className="flex overflow-hidden rounded-2xl bg-gray-200 md:rounded-l-none">
      <div className="flex flex-1 flex-col items-start gap-5 px-5 py-7 sm:px-7 sm:py-8">
        <h2 className="text-[20px] leading-[1.4] font-semibold text-slate-800 sm:text-[24px]">
          <span className="block">Not sure where to start?</span>
          <span className="block">Find your path in just 10 minutes.</span>
        </h2>
        <p className="max-w-[640px] text-[14px] leading-[1.5] text-slate-500">
          An AI-powered career clarity test. Answer a few questions to uncover your strengths,
          matching roles and learning path tailored just for you.
        </p>
        <Link
          to="/assessment/start"
          className="inline-flex h-14 w-full items-center justify-center rounded-2xl bg-indigo-600 px-8 text-[18px] text-white transition-colors hover:bg-indigo-700 focus-ring sm:w-auto sm:min-w-[372px] sm:text-[22px]"
        >
          Take Assessment Test
        </Link>
      </div>
      <img
        src={heroImage}
        alt=""
        width={294}
        height={271}
        className="hidden w-[296px] shrink-0 rounded-r-2xl object-cover md:block"
      />
    </div>

    <ul className="grid gap-6 md:grid-cols-3 xl:gap-24">
      {FEATURES.map(({ title, description, icon: Icon }) => (
        <li
          key={title}
          className="flex flex-col items-center gap-4 rounded-xl border border-slate-500 bg-slate-50 px-4 py-5 text-center"
        >
          <Icon size={40} strokeWidth={1.75} aria-hidden="true" className="text-blue-700" />
          <h2 className="text-[17px] font-medium text-blue-950">{title}</h2>
          <p className="text-[13px] leading-[1.6] text-slate-900">{description}</p>
        </li>
      ))}
    </ul>
  </>
);

const AreaHome = ({ area }: { area: Area }) => (
  <div className="flex flex-col items-start gap-4 rounded-2xl bg-gray-100 p-6 sm:p-8">
    <h2 className="font-heading text-[22px] leading-[1.25] font-bold text-slate-950 sm:text-[26px]">
      {area.title}
    </h2>
    <p className="max-w-[60ch] text-[14px] leading-[1.55] text-slate-600">{area.description}</p>
    <div className="flex flex-wrap gap-3">
      {area.links.map(({ label, to }, index) => (
        <Link key={to} to={to} className={index === 0 ? PRIMARY_ACTION : SECONDARY_ACTION}>
          {label}
        </Link>
      ))}
    </div>
  </div>
);

// Invitations are in-app only, so a waiting one is pointed out here; Tasks lists them (and shows
// a failed load with a retry)
const InvitationsNotice = () => {
  const { data } = useQuery(recruiterQueries.receivedInvitations());
  const open = data ? invitationTasks(data).length : 0;
  if (open === 0) return null;

  return (
    <Alert title={open === 1 ? 'You have a test invitation' : `You have ${open} test invitations`}>
      <Link to="/tasks" className={LINK_CLASS}>
        See your invitations
      </Link>
    </Alert>
  );
};

// Owners and admins of a new organisation get its first steps; the API decides who that is
const OrganisationSetup = () => {
  const { data: account } = useAccount();
  return account && accountCan(account, 'organisation.manage') ? <OnboardingChecklist /> : null;
};

export const Dashboard = () => {
  const { name, userType } = useCurrentUser();
  const firstName = firstNameOf(name);

  return (
    <div className="flex w-full flex-col gap-8 px-5 py-8 sm:px-8">
      <div>
        <h1 className="text-[28px] leading-[1.25] font-light text-slate-800 sm:text-[34px]">
          {firstName ? `Welcome, ${firstName}!` : 'Welcome!'}
        </h1>
        {userType === 'beginner' && (
          <p className="mt-4 text-[14px] text-slate-700">
            Take your first step to knowing your ideal career path
          </p>
        )}
      </div>

      <InvitationsNotice />
      {userType === 'organization' && <OrganisationSetup />}
      {(userType === 'self-test' || userType === 'recruiter') && <CreditsStrip />}
      {userType === 'beginner' ? <BeginnerHome /> : <AreaHome area={AREAS[userType]} />}
    </div>
  );
};
