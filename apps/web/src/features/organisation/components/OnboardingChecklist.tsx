import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { LuCircle, LuCircleCheck } from 'react-icons/lu';
import { LINK_CLASS } from '@careerline/ui/Button';
import { Section } from '@careerline/ui/Section';
import { organisationQueries } from '../api/organisation';

interface Step {
  readonly label: string;
  readonly to: string;
  readonly done: boolean;
}

// First steps for a new organisation, shown to owners and admins (organisation.manage) on the
// dashboard until every step is done. It is a guide, not a gate: while it loads, or if it can't
// load, the dashboard simply shows without it.
export const OnboardingChecklist = () => {
  const organisation = useQuery(organisationQueries.me());
  const progress = useQuery(organisationQueries.onboarding());
  if (!organisation.data || !progress.data) return null;

  const { description, website, country } = organisation.data;
  const steps: readonly Step[] = [
    {
      label: 'Describe your organisation',
      to: '/settings',
      done: Boolean(description || website || country),
    },
    { label: 'Upload your staff list', to: '/team/import', done: progress.data.roster },
    { label: 'Invite a colleague to help', to: '/users', done: progress.data.colleague },
    { label: 'Start your first team audit', to: '/team/audits/new', done: progress.data.audit },
  ];
  const finished = steps.filter((step) => step.done).length;
  if (finished === steps.length) return null;

  return (
    <Section title="Set up your organisation">
      <p className="text-[14px] text-slate-600">
        {finished} of {steps.length} done
      </p>
      <ol className="flex flex-col gap-3">
        {steps.map(({ label, to, done }) => (
          <li key={to} className="flex items-center gap-3 text-[15px]">
            {done ? (
              <>
                <LuCircleCheck aria-hidden="true" className="shrink-0 text-teal-700" size={20} />
                <span className="text-slate-500 line-through">{label}</span>
                <span className="sr-only">(done)</span>
              </>
            ) : (
              <>
                <LuCircle aria-hidden="true" className="shrink-0 text-slate-400" size={20} />
                <Link to={to} className={LINK_CLASS}>
                  {label}
                </Link>
              </>
            )}
          </li>
        ))}
      </ol>
    </Section>
  );
};
