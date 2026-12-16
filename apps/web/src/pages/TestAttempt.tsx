import { useCallback, useEffect, useRef, useState, type ReactNode } from 'react';
import { useQuery, useQueryClient } from '@tanstack/react-query';
import { Link, Navigate, useParams } from 'react-router-dom';
import { LuTriangleAlert } from 'react-icons/lu';
import { Alert } from '@careerline/ui/Alert';
import { PRIMARY_ACTION } from '@careerline/ui/Button';
import { formatClock, useCountdown } from '@careerline/ui/Countdown';
import { PageLoader } from '@careerline/ui/Loader';
import { SkillQuestion } from '../components/SkillQuestion';
import { TestLayout } from '../components/TestLayout';
import { queryKeys, type AttemptState } from '../lib/api';
import { API_ROUTES, hasStatus } from '@careerline/shared';
import { IntegrityMonitor } from '../features/assessments';
import { describeError } from '@careerline/shared';
import { attemptQueries, catalogQueries, useAnswer } from '../lib/api/queries';
import { clearAttempt, readAttempt, type SavedAttempt } from '../lib/tests/attemptStore';
import { LoadFailed } from '@careerline/ui/PageState';

const Panel = ({ title, children }: { title: string; children: ReactNode }) => (
  <div className="flex flex-col gap-4">
    <h2 className="font-heading text-[28px] leading-[1.25] font-bold text-slate-950">{title}</h2>
    {children}
  </div>
);

const TestEnded = ({
  testId,
  title,
  message,
}: {
  testId: number;
  title: string;
  message: string;
}) => {
  useEffect(() => clearAttempt(testId), [testId]);

  return (
    <Panel title={title}>
      <p className="text-[15px] text-slate-600">{message}</p>
      <Link to={`/tests/${testId}`} className={`${PRIMARY_ACTION} w-fit`}>
        Back to the test
      </Link>
    </Panel>
  );
};

const WARN_AT = 10 * 60 * 1000;

interface TimeLeftProps {
  readonly expiresAt: string;
  readonly serverNow?: string | null;
  readonly onTimeUp: () => void;
}

// The shared countdown (corrected by the server's clock), with a warning in the last minutes
const TimeLeft = ({ expiresAt, serverNow, onTimeUp }: TimeLeftProps) => {
  const timeLeft = useCountdown(expiresAt, serverNow, onTimeUp);
  const isUp = timeLeft === 0;

  return (
    <div className="flex flex-col gap-4">
      {!isUp && timeLeft <= WARN_AT && (
        <p
          role="alert"
          className="flex items-center gap-3 self-center bg-red-600 px-4 py-2 text-[14px] font-semibold text-white sm:text-[16px]"
        >
          <LuTriangleAlert size={24} aria-hidden="true" className="shrink-0" />
          Time is running out: {Math.ceil(timeLeft / 60000)} minutes left. Your test ends when the
          time runs out, and answers you have saved count towards your result.
        </p>
      )}
      <p role="timer" className="self-end text-[14px] font-medium text-slate-600">
        Time left {formatClock(timeLeft)}
      </p>
    </div>
  );
};

// 409 or 410: the attempt moved on without this page (answered in another tab, time ran out)
const isOutOfStep = (error: unknown) => hasStatus(error, 409, 410);

interface PlayerProps {
  readonly attempt: AttemptState;
  readonly onOutOfStep: () => void;
}

// The reply to an answer is the next question (or the end); it replaces the attempt in the cache
const Player = ({ attempt, onOutOfStep }: PlayerProps) => {
  const answer = useAnswer(attempt.attempt_id);
  const [selected, setSelected] = useState<string>();
  const sending = useRef(false);
  const question = attempt.question;

  if (!question) return null;

  const next = () => {
    if (selected === undefined || sending.current) return;
    sending.current = true;
    answer.mutate(
      { question_id: question.question_id, selected_option_id: Number(selected) },
      {
        onError: (answerError) => {
          if (isOutOfStep(answerError)) onOutOfStep();
          else sending.current = false;
        },
      },
    );
  };

  return (
    <div className="flex flex-col gap-6">
      {attempt.expires_at && (
        <TimeLeft
          expiresAt={attempt.expires_at}
          serverNow={attempt.server_now}
          onTimeUp={onOutOfStep}
        />
      )}
      {answer.isError && !isOutOfStep(answer.error) && (
        <Alert variant="error">{describeError(answer.error)}</Alert>
      )}
      <SkillQuestion
        questionNumber={question.position}
        questionCount={attempt.total_questions}
        text={question.question_text}
        options={question.options.map((option) => ({
          value: String(option.option_id),
          label: option.option_text,
        }))}
        selected={selected}
        onChange={setSelected}
        onNext={next}
        isLast={question.position === attempt.total_questions}
        isSubmitting={answer.isPending || answer.isSuccess}
      />
    </div>
  );
};

const Attempt = ({ saved }: { saved: SavedAttempt }) => {
  const { testId, attemptId } = saved;
  const client = useQueryClient();
  const query = useQuery(attemptQueries.attempt(attemptId));
  const attempt = query.data;
  const status = attempt?.status;

  useEffect(() => {
    if (status && status !== 'in_progress') clearAttempt(testId);
  }, [status, testId]);

  // Start again from what the API says now, with a loader in between
  const reload = useCallback(
    () => void client.resetQueries({ queryKey: queryKeys.attempts.attempt(attemptId) }),
    [client, attemptId],
  );

  if (!attempt) {
    if (query.isError && hasStatus(query.error, 403, 404)) {
      return (
        <TestEnded
          testId={testId}
          title="This test has ended"
          message="Start the test again to get a result."
        />
      );
    }

    if (query.isError) {
      return <LoadFailed error={query.error} onRetry={() => void query.refetch()} />;
    }

    return <PageLoader title="Loading your test" className="flex-1" />;
  }

  if (attempt.status === 'completed') {
    return <Navigate to={`/reports/${attempt.attempt_id}`} replace />;
  }

  if (attempt.status === 'expired') {
    return (
      <TestEnded
        testId={testId}
        title="Your time ran out"
        message="You did not answer enough questions in time for a result. Start the test again to get one."
      />
    );
  }

  if (attempt.status !== 'in_progress' || !attempt.question) {
    return (
      <TestEnded
        testId={testId}
        title="This test has ended"
        message="Start the test again to get a result."
      />
    );
  }

  return (
    <>
      {attempt.monitoring && (
        <IntegrityMonitor
          policy={attempt.monitoring}
          eventsPath={API_ROUTES.attempts.integrityEvents(attempt.attempt_id)}
        />
      )}
      <Player key={attempt.question.question_id} attempt={attempt} onOutOfStep={reload} />
    </>
  );
};

// The skill areas come from the test's details; the test runs without them if they fail to load
const AttemptScreen = ({ saved }: { saved: SavedAttempt }) => {
  const { data: test } = useQuery(catalogQueries.test(saved.testId));

  return (
    <TestLayout title={saved.title} skills={test?.subskills}>
      <Attempt saved={saved} />
    </TestLayout>
  );
};

export const TestAttempt = () => {
  const { testId } = useParams();
  const id = Number(testId);

  if (!Number.isInteger(id) || id <= 0) {
    return <Navigate to="/page-not-found" replace />;
  }

  const saved = readAttempt(id);
  if (!saved) return <Navigate to={`/tests/${id}`} replace />;

  return <AttemptScreen key={saved.attemptId} saved={saved} />;
};
