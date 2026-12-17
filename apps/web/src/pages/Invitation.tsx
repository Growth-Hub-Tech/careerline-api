import { useId, useState, type ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, Navigate, useLocation, useNavigate, useParams } from 'react-router-dom';
import { LuCheck } from 'react-icons/lu';
import { Alert } from '@careerline/ui/Alert';
import { AUTH_PATHS } from '../components/Auth';
import { Button } from '@careerline/ui/Button';
import { Checkbox } from '@careerline/ui/Checkbox';
import { Select } from '@careerline/ui/Select';
import { PageLoader } from '@careerline/ui/Loader';
import type { InvitationPublic } from '../lib/api';
import type { LevelName } from '@careerline/shared';
import { LEVEL_LABELS } from '../lib/tests/catalog';
import { describeError } from '@careerline/shared';
import { catalogQueries } from '../lib/api/queries';
import { recruiterQueries, useAcceptInvitation } from '../features/organisation';
import { MonitoringChecks, enterFullscreen } from '../features/assessments';
import { formatLongDate } from '@careerline/shared';
import { useUser } from '../lib/user';
import { saveAttempt } from '../lib/tests/attemptStore';

const AMBER_BUTTON =
  'inline-flex h-12 w-full items-center justify-center rounded-lg bg-amber-500 px-6 text-[18px] font-semibold text-slate-950 transition-colors hover:bg-amber-600 focus-ring';
const OUTLINE_BUTTON =
  'inline-flex h-12 w-full items-center justify-center rounded-lg border border-slate-200 bg-white px-6 text-[18px] font-semibold text-amber-700 transition-colors hover:bg-amber-50 focus-ring';

const Page = ({ children }: { children: ReactNode }) => (
  <div className="flex flex-1 items-start justify-center bg-gray-100 px-5 py-10 sm:py-16">
    <div className="w-full max-w-[1062px] rounded-2xl bg-white px-5 py-8 sm:px-12 sm:py-10">
      {children}
    </div>
  </div>
);

const Title = ({ children }: { children: ReactNode }) => (
  <h1 className="text-center text-[28px] leading-[1.2] font-bold text-slate-600 sm:text-[36px]">
    {children}
  </h1>
);

const InvalidLink = () => (
  <Page>
    <Title>This link is invalid or has expired</Title>
    <p className="mt-4 text-center text-[16px] text-slate-600">
      The invitation may have been cancelled, used already, or it is too old. Ask the organisation
      that invited you to send a new one.
    </p>
  </Page>
);

// enabled false: an organisation assessment, which is not a catalogue test
const useSkills = (testId: number, enabled = true) => {
  const { data } = useQuery({ ...catalogQueries.test(testId), enabled });
  return data;
};

const SkillChips = ({ testId }: { testId: number }) => {
  const labelId = useId();
  const test = useSkills(testId);
  if (!test || test.subskills.length === 0) return null;

  return (
    <div className="flex flex-col items-center gap-4 sm:flex-row sm:justify-center sm:gap-16">
      <p id={labelId} className="text-[16px] text-slate-600">
        Skills to be Tested
      </p>
      <ul aria-labelledby={labelId} className="flex flex-wrap justify-center gap-4 sm:gap-6">
        {test.subskills.map((skill) => (
          <li
            key={skill}
            className="rounded-xl bg-gray-200 px-4 py-4 text-[16px] font-medium text-slate-600 shadow-[0_2px_4px_rgba(32,37,49,0.12)]"
          >
            {skill}
          </li>
        ))}
      </ul>
    </div>
  );
};

// An organisation assessment: who is asking, what for, and what it covers
const AssessmentFacts = ({ invitation }: { invitation: InvitationPublic }) => {
  const { assessment, organisation } = invitation;
  if (!assessment) return null;

  return (
    <div className="grid gap-6 md:grid-cols-2">
      <section className="flex flex-col gap-2 rounded-xl border border-slate-200 p-5">
        <h2 className="text-[18px] font-semibold text-slate-700">About {invitation.invited_by}</h2>
        {organisation?.description && (
          <p className="text-[15px] text-slate-600">{organisation.description}</p>
        )}
        <dl className="grid grid-cols-[auto_1fr] gap-x-4 gap-y-1 text-[14px] text-slate-600">
          {organisation?.industry && (
            <>
              <dt className="font-medium">Industry</dt>
              <dd>{organisation.industry}</dd>
            </>
          )}
          {organisation?.country && (
            <>
              <dt className="font-medium">Country</dt>
              <dd>{organisation.country}</dd>
            </>
          )}
          {organisation?.website && (
            <>
              <dt className="font-medium">Website</dt>
              <dd className="break-all">{organisation.website}</dd>
            </>
          )}
        </dl>
      </section>
      <section className="flex flex-col gap-2 rounded-xl border border-slate-200 p-5">
        <h2 className="text-[18px] font-semibold text-slate-700">{assessment.name}</h2>
        {assessment.description && (
          <p className="text-[15px] text-slate-600">{assessment.description}</p>
        )}
        <p className="text-[14px] text-slate-600">
          {assessment.question_count} questions · {assessment.time_limit_minutes} minutes ·{' '}
          {assessment.skills.join(', ')}
        </p>
      </section>
    </div>
  );
};

// Before signing in: who invited the person, to what, and how to carry on
const Welcome = ({ invitation }: { invitation: InvitationPublic }) => {
  const location = useLocation();

  return (
    <Page>
      <div className="flex flex-col gap-10">
        <div className="flex flex-col items-center gap-4 text-center text-[18px] text-slate-500 sm:text-[20px]">
          <h1 className="sr-only">Your test invitation</h1>
          <p>
            Invited by: <span className="font-medium text-slate-600">{invitation.invited_by}</span>
          </p>
          <p>
            Test: <span className="font-medium text-slate-600">{invitation.test_title}</span>
          </p>
        </div>

        {invitation.assessment ? (
          <AssessmentFacts invitation={invitation} />
        ) : (
          <SkillChips testId={invitation.test_id} />
        )}

        <p className="text-center text-[20px] font-medium text-slate-600 sm:text-[24px]">
          Expires on {formatLongDate(invitation.expires_at)}.
        </p>

        <p className="flex items-start gap-4 bg-gray-100 px-5 py-5 text-[15px] leading-[1.6] text-slate-700 sm:px-6 sm:text-[16px]">
          <span
            aria-hidden="true"
            className="mt-0.5 flex size-5 shrink-0 items-center justify-center rounded-full bg-amber-500 text-white"
          >
            <LuCheck size={12} strokeWidth={3} />
          </span>
          When you start, you agree to share this test’s result with {invitation.invited_by}. They
          see your score, level, strengths and weaknesses for this test only, not your other results
          or your answers.
        </p>

        {/* has_account tells which one applies; unknown (an older API): both */}
        <div
          className={`grid gap-8 md:gap-16 ${invitation.has_account == null ? 'md:grid-cols-2' : 'mx-auto w-full max-w-[560px]'}`}
        >
          {invitation.has_account !== true && (
            <section className="flex flex-col justify-between gap-8 rounded-sm border border-slate-200 p-5 shadow-[0_2px_6px_rgba(32,37,49,0.06)]">
              <div className="flex flex-col gap-3">
                <h2 className="text-[26px] font-semibold text-slate-700 sm:text-[32px]">
                  For New Candidate
                </h2>
                <p className="text-[16px] text-slate-600">
                  Create your account with the email address this invitation was sent to
                  {invitation.email ? ` (${invitation.email})` : ''}. Your test then waits for you
                  in Tasks.
                </p>
              </div>
              <Link
                to={
                  invitation.email
                    ? `${AUTH_PATHS.signUp}?email=${encodeURIComponent(invitation.email)}&invitation=${encodeURIComponent(invitation.token)}`
                    : AUTH_PATHS.signUp
                }
                state={{ from: location }}
                className={AMBER_BUTTON}
              >
                Create Account and Continue
              </Link>
            </section>
          )}
          {invitation.has_account !== false && (
            <section className="flex flex-col justify-between gap-8 rounded-sm border border-slate-200 p-5 shadow-[0_2px_6px_rgba(32,37,49,0.06)]">
              <div className="flex flex-col gap-3">
                <h2 className="text-[26px] font-semibold text-slate-700 sm:text-[32px]">
                  For Existing Account
                </h2>
                <p className="text-[20px] text-slate-500 sm:text-[24px]">
                  Already have an account?
                </p>
              </div>
              <Link to={AUTH_PATHS.signIn} state={{ from: location }} className={OUTLINE_BUTTON}>
                Sign in to Continue
              </Link>
            </section>
          )}
        </div>
      </div>
    </Page>
  );
};

const RULES = [
  'Find a quiet space where you will not be interrupted',
  'Answer on your own, without help from people or tools',
  'Your answers are saved as you go',
  'You have just one attempt',
] as const;

const Fact = ({ label, value }: { label: string; value: ReactNode }) => (
  <div className="flex flex-col items-center justify-center gap-5 rounded-xl bg-gray-200 px-4 py-10 text-center text-[16px] text-slate-600 sm:text-[17px]">
    <dt>{label}</dt>
    <dd>{value}</dd>
  </div>
);

type Claims = Readonly<Record<string, LevelName>>;

// Optional: the level the candidate says they have in each skill, shown beside the measured one
const ClaimedLevels = ({
  assessment,
  claims,
  onChange,
}: {
  readonly assessment: NonNullable<InvitationPublic['assessment']>;
  readonly claims: Claims;
  readonly onChange: (claims: Claims) => void;
}) => (
  <fieldset className="flex flex-col gap-4">
    <legend className="mb-2 text-[18px] font-semibold text-slate-700">
      Your level in each skill (optional)
    </legend>
    <p className="text-[15px] text-slate-600">
      The organisation sees it beside the level your answers show. It never changes your score.
    </p>
    <div className="grid gap-4 sm:grid-cols-2">
      {(assessment.skill_ids ?? []).map((skillId, index) => (
        <Select
          key={skillId}
          label={assessment.skills[index] ?? `Skill ${index + 1}`}
          options={[
            { value: '', label: 'Prefer not to say' },
            ...Object.entries(LEVEL_LABELS).map(([value, label]) => ({ value, label })),
          ]}
          value={claims[skillId] ?? ''}
          onChange={(event) => {
            const { [skillId]: _dropped, ...rest } = claims;
            onChange(
              event.target.value ? { ...rest, [skillId]: event.target.value as LevelName } : rest,
            );
          }}
        />
      ))}
    </div>
  </fieldset>
);

// Signed in: what the test is, the rules, and the start button
const Ready = ({ token, invitation }: { token: string; invitation: InvitationPublic }) => {
  const navigate = useNavigate();
  const user = useUser();
  const accept = useAcceptInvitation(token);
  const test = useSkills(invitation.test_id, !invitation.assessment);
  const [agreed, setAgreed] = useState<ReadonlySet<string>>(new Set());
  const [cameraPassed, setCameraPassed] = useState(false);
  const [claims, setClaims] = useState<Claims>({});
  const monitoring = invitation.monitoring;
  const rulesId = useId();
  const consents = invitation.consents_required ?? [];
  const wrongAccount =
    invitation.email !== null &&
    invitation.email !== undefined &&
    user !== null &&
    user.email.toLowerCase() !== invitation.email;

  const open = (accepted: InvitationPublic) => {
    if (accepted.assessment_attempt_id != null) {
      navigate(`/assessment-attempts/${accepted.assessment_attempt_id}`, {
        state: { integrityEvents: cameraPassed ? ['camera_check_passed'] : [] },
      });
      return;
    }
    if (accepted.attempt_id === null) return;
    saveAttempt({
      testId: invitation.test_id,
      title: invitation.test_title,
      attemptId: accepted.attempt_id,
    });
    navigate(`/tests/${invitation.test_id}/attempt`);
  };

  const started =
    invitation.status === 'accepted' &&
    (invitation.assessment_attempt_id != null || invitation.attempt_id !== null);

  const toggle = (kind: string, on: boolean) =>
    setAgreed((current) => {
      const next = new Set(current);
      if (on) next.add(kind);
      else next.delete(kind);
      return next;
    });

  // Asked for inside the click, as browsers require; refused or unsupported, it only logs
  const fullscreen = () => {
    if (monitoring?.fullscreen === 'required') void enterFullscreen();
  };

  const start = () => {
    fullscreen();
    accept.mutate(
      {
        consents: consents.map(({ kind, version }) => ({ kind, version })),
        ...(Object.keys(claims).length > 0 ? { claimed_levels: claims } : {}),
      },
      { onSuccess: open },
    );
  };
  const cameraMissing = monitoring?.camera_check === 'required' && !cameraPassed;

  return (
    <Page>
      <div className="flex flex-col gap-8">
        <div className="flex flex-col gap-4">
          <Title>Show What You Can Really Do</Title>
          <p className="mx-auto max-w-[70ch] text-[16px] font-semibold text-slate-600 sm:text-[17px]">
            {invitation.invited_by} invites you to take a skill test in {invitation.test_title}.
            This is your chance to let your real skill speak, not your CV.
          </p>
          {invitation.message && (
            <blockquote className="mx-auto max-w-[70ch] border-l-4 border-amber-500 pl-4 text-[15px] text-slate-700 italic">
              {invitation.message}
            </blockquote>
          )}
        </div>

        {invitation.assessment && <AssessmentFacts invitation={invitation} />}

        <dl className="grid gap-4 sm:grid-cols-3 sm:gap-10">
          <Fact label="Candidate" value={invitation.full_name} />
          <Fact label="Duration" value={`${invitation.duration_minutes} mins`} />
          {invitation.assessment ? (
            <Fact label="Questions" value={invitation.assessment.question_count} />
          ) : (
            test && <Fact label="Questions" value={test.question_count} />
          )}
        </dl>

        {wrongAccount && (
          <Alert variant="warning">
            This invitation is for {invitation.email}. Sign out and sign in with that email to
            accept it.
          </Alert>
        )}

        <section
          aria-labelledby={rulesId}
          className="flex flex-col gap-4 rounded-xl bg-gray-100 py-5"
        >
          <h2 id={rulesId} className="px-5 text-[28px] font-semibold text-slate-600 sm:text-[34px]">
            Before You Start
          </h2>
          <ul className="flex flex-col gap-5 px-5 text-[16px] text-slate-600 sm:text-[17px]">
            {RULES.map((rule) => (
              <li key={rule} className="flex items-center gap-5">
                <span
                  aria-hidden="true"
                  className="flex size-5 shrink-0 items-center justify-center rounded-full bg-amber-500 text-white"
                >
                  <LuCheck size={12} strokeWidth={3} />
                </span>
                {rule}
              </li>
            ))}
          </ul>
          <p className="flex items-center gap-5 rounded-lg bg-red-600 px-5 py-2 text-[16px] font-medium text-white sm:text-[17px]">
            <span
              aria-hidden="true"
              className="flex size-5 shrink-0 items-center justify-center rounded-full border-2 border-white"
            >
              <LuCheck size={11} strokeWidth={3} />
            </span>
            One attempt only: the time cannot be paused once started
          </p>
        </section>

        {monitoring && !started && (
          <MonitoringChecks
            token={token}
            policy={monitoring}
            accommodation={invitation.accommodation}
            cameraPassed={cameraPassed}
            onCameraPassed={() => setCameraPassed(true)}
          />
        )}

        {accept.isError && <Alert variant="error">{describeError(accept.error)}</Alert>}

        {started && !accept.isSuccess ? (
          <Button
            variant="accent"
            onClick={() => {
              fullscreen();
              open(invitation);
            }}
            className="h-16 text-[24px] font-bold sm:h-[76px] sm:text-[32px]"
          >
            Continue the Test
          </Button>
        ) : (
          <>
            {invitation.assessment && (invitation.assessment.skill_ids ?? []).length > 0 && (
              <ClaimedLevels
                assessment={invitation.assessment}
                claims={claims}
                onChange={setClaims}
              />
            )}
            <fieldset className="flex flex-col gap-5">
              <legend className="mb-2 text-[18px] font-semibold text-slate-700">
                Before you start, please confirm
              </legend>
              {consents.map((consent) => (
                <Checkbox
                  key={consent.kind}
                  label={consent.text}
                  checked={agreed.has(consent.kind)}
                  onChange={(event) => toggle(consent.kind, event.target.checked)}
                />
              ))}
              <Button
                variant="accent"
                disabled={
                  wrongAccount ||
                  cameraMissing ||
                  consents.some((consent) => !agreed.has(consent.kind))
                }
                isLoading={accept.isPending || accept.isSuccess}
                onClick={start}
                className="h-16 text-[24px] font-bold sm:h-[76px] sm:text-[32px]"
              >
                Start Test Now
              </Button>
            </fieldset>
          </>
        )}

        <p className="text-center text-[14px] text-slate-600">
          Note that once you start, you cannot pause the timer.
        </p>
      </div>
    </Page>
  );
};

const Finished = ({ invitation }: { invitation: InvitationPublic }) => (
  <Page>
    <Title>You have finished this test</Title>
    <p className="mt-4 text-center text-[16px] text-slate-600">
      {invitation.invited_by} has your result for {invitation.test_title}.
    </p>
  </Page>
);

const InvitationDetails = ({ token }: { token: string }) => {
  const user = useUser();
  const { data: invitation, isError } = useQuery(recruiterQueries.invitation(token));

  if (isError) return <InvalidLink />;
  if (!invitation) return <PageLoader title="Checking your invitation" className="flex-1" />;
  if (invitation.status === 'expired' || invitation.status === 'revoked') return <InvalidLink />;
  if (invitation.status === 'completed') return <Finished invitation={invitation} />;

  // Invitations go to accounts: the invited person signs in with the email they were invited at
  return user ? (
    <Ready token={token} invitation={invitation} />
  ) : (
    <Welcome invitation={invitation} />
  );
};

export const Invitation = () => {
  const { token } = useParams();

  if (!token) return <Navigate to="/page-not-found" replace />;

  return <InvitationDetails key={token} token={token} />;
};
