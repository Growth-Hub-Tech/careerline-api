import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, Navigate, useLocation, useNavigate, useParams } from 'react-router-dom';
import { Alert } from '@careerline/ui/Alert';
import { Button, PRIMARY_ACTION } from '@careerline/ui/Button';
import { Countdown } from '@careerline/ui/Countdown';
import { ConfirmDialog } from '@careerline/ui/Dialog';
import { QueryState } from '@careerline/ui/PageState';
import { ProgressBar } from '@careerline/ui/ProgressBar';
import { describeError } from '@careerline/shared';
import { API_ROUTES } from '@careerline/shared';
import type { AssessmentAttemptState, IntegrityEventType } from '@careerline/shared';
import { assessmentAttemptQueries, useSaveAnswer, useSubmitAssessment } from '../api/assessments';
import { CandidateQuestion } from '../components/CandidateQuestion';
import { ResultSharingPanel } from '../components/ResultSharingPanel';
import { IntegrityMonitor } from '../integrity/IntegrityMonitor';

interface StartState {
  // checks passed on the start screen, recorded once the attempt exists
  readonly integrityEvents?: readonly IntegrityEventType[];
}

// The start screen's events, read once: a reload must not record them again
const useStartEvents = () => {
  const location = useLocation();
  const navigate = useNavigate();
  const [events] = useState((location.state as StartState | null)?.integrityEvents);
  useEffect(() => {
    if (events) void navigate(location.pathname, { replace: true, state: null });
  }, [events, location.pathname, navigate]);
  return events;
};

const Submitted = ({ state }: { state: AssessmentAttemptState }) => (
  <div className="flex flex-col gap-4">
    <h1 className="page-title">You have submitted {state.assessment_name}</h1>
    {state.ended_by === 'time_up' && (
      <Alert variant="info">The time ran out, so your saved answers were submitted.</Alert>
    )}
    {state.evaluation_status === 'pending_evaluation' && (
      <Alert variant="info">
        Your written answers are being marked. Your score appears here once they are.
      </Alert>
    )}
    {state.score !== null && state.score !== undefined && (
      <p className="text-lg text-slate-700">
        Your score: <strong>{state.score}%</strong>
        {state.passed !== null && state.passed !== undefined && (
          <> · {state.passed ? 'You reached the passing score.' : 'Below the passing score.'}</>
        )}
      </p>
    )}
    <p className="text-body text-slate-600">
      {state.organisation_name} can now see your result and answers for this assessment.
    </p>
    {state.evaluation_status === 'scored' && (
      <ResultSharingPanel target={{ kind: 'assessment', id: state.attempt_id }} />
    )}
    <Link to="/tasks" className={`${PRIMARY_ACTION} w-fit`}>
      Back to my tasks
    </Link>
  </div>
);

// Answers save as they are chosen: say so, and say when one did not
const SaveStatus = ({
  save,
  answered,
}: {
  save: ReturnType<typeof useSaveAnswer>;
  answered: number;
}) => {
  const text = save.isPending
    ? 'Saving your answer…'
    : save.isError
      ? 'Your last answer was not saved. Choose it again.'
      : answered > 0
        ? 'All answers saved'
        : 'Answers save as you choose them';
  return (
    <p
      aria-live="polite"
      className={`text-caption ${save.isError ? 'font-medium text-red-700' : 'text-slate-600'}`}
    >
      {text}
    </p>
  );
};

const Questions = ({ state, refetch }: { state: AssessmentAttemptState; refetch: () => void }) => {
  const save = useSaveAnswer(state.attempt_id);
  const submit = useSubmitAssessment(state.attempt_id);
  const [confirming, setConfirming] = useState(false);
  const startEvents = useStartEvents();
  const responses = state.responses ?? {};
  const answered = Object.keys(state.answers).length + Object.keys(responses).length;

  return (
    <div className="flex flex-col gap-8">
      <header className="sticky top-0 z-10 -mx-5 flex flex-col gap-3 border-b border-slate-200 bg-white/95 px-5 py-4 backdrop-blur sm:-mx-10 sm:px-10">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
          <div className="flex flex-col gap-1">
            <h1 className="page-title">{state.assessment_name}</h1>
            <p className="text-body text-slate-600">For {state.organisation_name}</p>
          </div>
          <Countdown expiresAt={state.expires_at} serverNow={state.server_now} onTimeUp={refetch} />
        </div>
        <div className="flex flex-col gap-1">
          <ProgressBar
            label={`${answered} of ${state.questions.length} answered`}
            value={answered}
            max={state.questions.length}
            size="sm"
          />
          <SaveStatus save={save} answered={answered} />
        </div>
      </header>

      <p className="text-body text-slate-700">
        Answer every question; you can change an answer until you submit. When the time runs out,
        your saved answers are submitted for you.
      </p>

      {state.monitoring && (
        <IntegrityMonitor
          policy={state.monitoring}
          eventsPath={API_ROUTES.assessmentAttempts.integrityEvents(state.attempt_id)}
          initialEvents={startEvents}
        />
      )}

      {save.isError && <Alert variant="error">{describeError(save.error)}</Alert>}

      <ol className="flex flex-col gap-6">
        {state.questions.map((question) => (
          <li
            key={question.question_id}
            className="flex flex-col gap-3 rounded-xl border border-slate-200 p-5"
          >
            <CandidateQuestion
              question={question}
              chosen={state.answers[String(question.question_id)] ?? []}
              response={responses[String(question.question_id)]}
              disabled={save.isPending}
              onChoose={(selected) => save.save({ question_id: question.question_id, selected })}
              onRespond={(response) => save.save({ question_id: question.question_id, response })}
            />
          </li>
        ))}
      </ol>

      {submit.isError && <Alert variant="error">{describeError(submit.error)}</Alert>}
      <Button
        variant="accent"
        fullWidth={false}
        className="self-start"
        isLoading={submit.isPending}
        onClick={() => setConfirming(true)}
      >
        Submit my answers
      </Button>

      <ConfirmDialog
        open={confirming}
        title="Submit your answers?"
        description={`${
          answered < state.questions.length
            ? `You have answered ${answered} of ${state.questions.length} questions. Unanswered questions count as wrong. `
            : ''
        }You cannot change your answers after this. ${state.organisation_name} will see your result and answers.`}
        confirmLabel="Submit"
        isPending={submit.isPending}
        onConfirm={() => submit.submit(() => setConfirming(false))}
        onClose={() => setConfirming(false)}
      />
    </div>
  );
};

export const TakeAssessment = () => {
  const { attemptId } = useParams();
  const id = Number(attemptId);
  const attempt = useQuery({ ...assessmentAttemptQueries.attempt(id), enabled: id > 0 });

  if (!(id > 0)) return <Navigate to="/page-not-found" replace />;

  return (
    <div className="flex w-full max-w-[860px] flex-col gap-8 px-5 py-10 sm:px-10">
      <QueryState query={attempt} loadingTitle="Loading your assessment">
        {(state) =>
          state.status === 'submitted' ? (
            <Submitted state={state} />
          ) : (
            <Questions state={state} refetch={() => void attempt.refetch()} />
          )
        }
      </QueryState>
    </div>
  );
};
