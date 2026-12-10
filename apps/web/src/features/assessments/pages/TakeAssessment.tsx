import { useEffect, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, Navigate, useParams } from 'react-router-dom';
import { Alert } from '@careerline/ui/Alert';
import { Button, PRIMARY_ACTION } from '@careerline/ui/Button';
import { ConfirmDialog } from '@careerline/ui/Dialog';
import { QueryState } from '@careerline/ui/PageState';
import { describeError } from '@careerline/shared';
import type { AssessmentAttemptState } from '@careerline/shared';
import { assessmentAttemptQueries, useSaveAnswer, useSubmitAssessment } from '../api/assessments';

const secondsLeft = (expiresAt: string) =>
  Math.max(0, Math.floor((new Date(expiresAt).getTime() - Date.now()) / 1000));

const clock = (seconds: number) =>
  `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;

// The time left; when it reaches 0 the page asks the server again, which submits the attempt
const Countdown = ({ expiresAt, onTimeUp }: { expiresAt: string; onTimeUp: () => void }) => {
  const [left, setLeft] = useState(() => secondsLeft(expiresAt));

  useEffect(() => {
    const timer = setInterval(() => {
      const next = secondsLeft(expiresAt);
      setLeft(next);
      if (next === 0) {
        clearInterval(timer);
        onTimeUp();
      }
    }, 1000);
    return () => clearInterval(timer);
  }, [expiresAt, onTimeUp]);

  return (
    <p
      className={`rounded-lg px-3 py-1.5 text-[15px] font-semibold tabular-nums ${
        left < 120 ? 'bg-red-50 text-red-700' : 'bg-slate-100 text-slate-700'
      }`}
      aria-live={left < 120 ? 'polite' : 'off'}
    >
      Time left {clock(left)}
    </p>
  );
};

const Submitted = ({ state }: { state: AssessmentAttemptState }) => (
  <div className="flex flex-col gap-4">
    <h1 className="page-title">You have submitted {state.assessment_name}</h1>
    {state.ended_by === 'time_up' && (
      <Alert variant="info">The time ran out, so your saved answers were submitted.</Alert>
    )}
    {state.score !== null && state.score !== undefined && (
      <p className="text-[18px] text-slate-700">
        Your score: <strong>{state.score}%</strong>
        {state.passed !== null && state.passed !== undefined && (
          <> · {state.passed ? 'You reached the passing score.' : 'Below the passing score.'}</>
        )}
      </p>
    )}
    <p className="text-[15px] text-slate-600">
      {state.organisation_name} can now see your result and answers for this assessment.
    </p>
    <Link to="/tasks" className={`${PRIMARY_ACTION} w-fit`}>
      Back to my tasks
    </Link>
  </div>
);

const Questions = ({ state, refetch }: { state: AssessmentAttemptState; refetch: () => void }) => {
  const save = useSaveAnswer(state.attempt_id);
  const submit = useSubmitAssessment(state.attempt_id);
  const [confirming, setConfirming] = useState(false);
  const answered = Object.keys(state.answers).length;

  const choose = (questionId: number, selected: number[]) =>
    save.mutate({ question_id: questionId, selected });

  return (
    <div className="flex flex-col gap-8">
      <header className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between">
        <div className="flex flex-col gap-1">
          <h1 className="page-title">{state.assessment_name}</h1>
          <p className="text-[15px] text-slate-600">
            For {state.organisation_name} · {answered} of {state.questions.length} answered ·
            answers save as you choose them
          </p>
        </div>
        <Countdown expiresAt={state.expires_at} onTimeUp={refetch} />
      </header>

      {save.isError && <Alert variant="error">{describeError(save.error)}</Alert>}

      <ol className="flex flex-col gap-6">
        {state.questions.map((question) => {
          const chosen = state.answers[String(question.question_id)] ?? [];
          const many = question.format === 'multiple_choice';
          return (
            <li
              key={question.question_id}
              className="flex flex-col gap-3 rounded-xl border border-slate-200 p-5"
            >
              <fieldset className="flex flex-col gap-3">
                <legend className="text-[16px] font-medium whitespace-pre-line text-slate-800">
                  {question.position}. {question.prompt}
                  {many && (
                    <span className="block text-[13px] font-normal text-slate-500">
                      Choose every correct answer
                    </span>
                  )}
                </legend>
                {question.options.map((option, index) => {
                  const checked = chosen.includes(index);
                  return (
                    <label
                      key={option}
                      className="flex cursor-pointer items-start gap-3 rounded-lg border border-slate-200 px-4 py-3 has-[:checked]:border-indigo-600 has-[:checked]:bg-indigo-50"
                    >
                      <input
                        type={many ? 'checkbox' : 'radio'}
                        name={`question-${question.question_id}`}
                        className="mt-1"
                        checked={checked}
                        disabled={save.isPending}
                        onChange={() =>
                          choose(
                            question.question_id,
                            many
                              ? checked
                                ? chosen.filter((i) => i !== index)
                                : [...chosen, index]
                              : [index],
                          )
                        }
                      />
                      <span className="text-[15px] text-slate-700">{option}</span>
                    </label>
                  );
                })}
              </fieldset>
            </li>
          );
        })}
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
        description={
          answered < state.questions.length
            ? `You have answered ${answered} of ${state.questions.length} questions. Unanswered questions count as wrong.`
            : 'You cannot change them after this.'
        }
        confirmLabel="Submit"
        isPending={submit.isPending}
        onConfirm={() => submit.mutate(undefined, { onSettled: () => setConfirming(false) })}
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
