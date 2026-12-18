import { useId, useRef } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, Navigate, useParams } from 'react-router-dom';
import { Alert } from '@careerline/ui/Alert';
import { Button, PRIMARY_ACTION, SECONDARY_ACTION } from '@careerline/ui/Button';
import { ChangeBlock } from '../components/ChangeBlock';
import { DecisionNote } from '@careerline/ui/DecisionNote';
import { ProgrammeCard } from '../components/ProgrammeCard';
import { QueryState } from '@careerline/ui/PageState';
import type { ResultDetail, ResultRecommendation, SubskillScore } from '../lib/api';
import { describeError } from '@careerline/shared';
import {
  programmeQueries,
  resultQueries,
  useDownloadReport,
  useRecordProgrammeClick,
} from '../lib/api/queries';
import { formatDate, formatPercent } from '@careerline/shared';
import { LEVEL_LABELS } from '../lib/tests/catalog';
import { ResultSharingPanel } from '../features/assessments';

const STILL_PREPARING = 'Your report is still being prepared. Try again in a minute.';
const NOT_CREATED = 'We could not create your report. Try again in a few minutes.';

const Arcs = () => (
  <div
    aria-hidden="true"
    className="pointer-events-none absolute -top-10 right-0 hidden h-[280px] w-[400px] overflow-hidden sm:block"
  >
    <span className="absolute top-[-140px] left-0 size-[420px] rounded-full bg-indigo-100" />
    <span className="absolute top-[-140px] left-[100px] size-[420px] rounded-full bg-amber-100" />
    <span className="absolute top-[-140px] left-[200px] size-[420px] rounded-full bg-emerald-100" />
  </div>
);

interface SummaryCardProps {
  readonly title: string;
  readonly items: readonly string[];
  readonly tone: 'teal' | 'orange';
}

const SummaryCard = ({ title, items, tone }: SummaryCardProps) => {
  const headingId = useId();

  return (
    <section
      aria-labelledby={headingId}
      className="flex flex-col gap-3 rounded-lg bg-gray-100 p-6 text-[13px] leading-[1.5] text-slate-700"
    >
      <h2
        id={headingId}
        className={`text-[15px] font-semibold ${tone === 'teal' ? 'text-teal-700' : 'text-orange-700'}`}
      >
        {title}
      </h2>
      {items.length > 0 ? (
        items.map((item) => <p key={item}>{item}</p>)
      ) : (
        <p>Nothing stood out this time.</p>
      )}
    </section>
  );
};

// The PDF opens once it is ready; while it is still being made the button says so
const DownloadReport = ({ resultId }: { resultId: number }) => {
  const download = useDownloadReport(resultId);
  const busy = useRef(false);

  const start = () => {
    if (busy.current) return;
    busy.current = true;
    download.mutate(undefined, {
      onSuccess: (report) => {
        if (report.status === 'ready' && report.download_url) {
          window.location.assign(report.download_url);
        }
      },
      onSettled: () => {
        busy.current = false;
      },
    });
  };

  const report = download.data;
  let message: string | undefined;
  if (download.isError) message = describeError(download.error);
  else if (report && !(report.status === 'ready' && report.download_url)) {
    message = report.status === 'generating' ? STILL_PREPARING : NOT_CREATED;
  }
  const isPreparing = download.isPending;

  return (
    <div className="flex w-full max-w-[420px] flex-col items-center gap-3">
      {message && <Alert variant="error">{message}</Alert>}
      <Button
        variant="accent"
        fullWidth={false}
        isLoading={isPreparing}
        onClick={start}
        className="min-w-[260px] text-[14px]"
      >
        {isPreparing ? 'Preparing your report...' : 'Download your report'}
      </Button>
    </div>
  );
};

const SkillArea = ({ subskill }: { subskill: SubskillScore }) => {
  const labelId = useId();
  const score = Math.round(subskill.percentage_score);

  return (
    <li className="grid grid-cols-[1fr_auto] items-center gap-x-4 gap-y-3 bg-slate-200 px-3 py-4 sm:grid-cols-[10rem_1fr_5rem] sm:px-2 sm:py-5">
      <span id={labelId} className="order-1 text-[15px] text-slate-950 sm:text-[17px]">
        {subskill.subskill_name}
      </span>
      <div
        role="progressbar"
        aria-labelledby={labelId}
        aria-valuemin={0}
        aria-valuemax={100}
        aria-valuenow={score}
        className="order-3 col-span-2 h-6 w-full overflow-hidden rounded-lg bg-slate-50 sm:order-2 sm:col-span-1 sm:h-8"
      >
        <div className="h-full rounded-lg bg-teal-700" style={{ width: `${score}%` }} />
      </div>
      <span className="order-2 text-right text-[17px] font-semibold text-slate-950 sm:order-3 sm:text-[20px]">
        {score}%
      </span>
    </li>
  );
};

const NamedList = ({ title, items }: { title: string; items: readonly string[] }) => {
  const headingId = useId();

  return (
    <div className="flex flex-col gap-4">
      <h3 id={headingId} className="text-[18px] font-semibold text-slate-950 sm:text-[20px]">
        {title}
      </h3>
      <ul
        aria-labelledby={headingId}
        className="flex list-disc flex-col gap-1 pl-6 text-[16px] font-semibold text-slate-950 sm:text-[20px]"
      >
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  );
};

// The claimed level never counts as the level: the test decides it
const CLAIM_TEXT: Record<NonNullable<ResultDetail['claim_check']>, string> = {
  matches: 'Your assessed level matches the level you claimed.',
  above_claim: 'You were assessed above the level you claimed.',
  below_claim:
    'You were assessed below the level you claimed. The steps below show what to work on next.',
};

const SkillReport = ({ result }: { result: ResultDetail }) => {
  const headingId = useId();
  const level = LEVEL_LABELS[result.level];

  return (
    <section aria-labelledby={headingId} className="flex w-full max-w-[1100px] flex-col gap-6">
      <div className="flex flex-col gap-6 bg-white p-5 sm:max-w-[900px] sm:p-12">
        <h2 id={headingId} className="text-[24px] font-bold text-slate-950 sm:text-[32px]">
          CareerLine AI Skill Report
        </h2>
        <div className="grid gap-3 text-[17px] font-semibold text-slate-950 sm:grid-cols-2 sm:text-[22px]">
          <p>Skill: {result.skill_name}</p>
          <p>Date: {formatDate(result.completed_at)}</p>
          <p>Assessed level: {level}</p>
          {result.claimed_level && <p>Your claimed level: {LEVEL_LABELS[result.claimed_level]}</p>}
        </div>
        {result.claim_check && (
          <p className="text-[15px] text-slate-600">{CLAIM_TEXT[result.claim_check]}</p>
        )}

        {result.subskills.length > 0 && (
          <div className="flex flex-col gap-4">
            <h3 className="text-[17px] font-semibold text-slate-950">Skill Areas</h3>
            <ul className="flex flex-col gap-3">
              {result.subskills.map((subskill) => (
                <SkillArea key={subskill.subskill_id} subskill={subskill} />
              ))}
            </ul>
          </div>
        )}
      </div>

      <div className="grid gap-8 sm:grid-cols-2">
        <NamedList title="Strengths" items={result.strengths} />
        <NamedList title="Weaknesses" items={result.gaps} />
      </div>
    </section>
  );
};

const describeBenchmark = ({ skill_name, level, percentile }: ResultDetail) => {
  const benchmark = `Your answers are scored against the CareerLine benchmark for ${skill_name} at the ${LEVEL_LABELS[level]} level.`;
  return percentile === null
    ? benchmark
    : `${benchmark} You scored higher than ${percentile}% of people who took this test.`;
};

// A programme opens through the click record, so referrals from a result can be counted
const MatchedProgramme = ({ programmeId, resultId }: { programmeId: number; resultId: number }) => {
  const { data: programme } = useQuery(programmeQueries.detail(programmeId));
  const recordClick = useRecordProgrammeClick();
  if (!programme) return null;

  const open = () =>
    recordClick.mutate(
      { programmeId, click: { source: 'result', result_id: resultId } },
      { onSuccess: (click) => window.location.assign(click.redirect_url) },
    );

  return (
    <ProgrammeCard programme={programme} headingLevel={4} className="bg-white">
      {recordClick.isError && <Alert variant="error">{describeError(recordClick.error)}</Alert>}
      <Button
        fullWidth={false}
        className="self-start"
        isLoading={recordClick.isPending || recordClick.isSuccess}
        onClick={open}
      >
        Go to programme
      </Button>
    </ProgrammeCard>
  );
};

const NextSteps = ({
  recommendations,
  resultId,
  learningPathId,
}: {
  recommendations: readonly ResultRecommendation[];
  resultId: number;
  learningPathId: number | null | undefined;
}) => {
  const headingId = useId();
  if (recommendations.length === 0) return null;

  return (
    <section
      aria-labelledby={headingId}
      className="flex w-full max-w-[1100px] flex-col gap-6 rounded-3xl bg-amber-100 p-5 sm:p-10"
    >
      <h2 id={headingId} className="text-[24px] font-bold text-slate-950 sm:text-[28px]">
        What to do next
      </h2>
      {learningPathId !== null && learningPathId !== undefined && (
        <Link to={`/learning/${learningPathId}`} className={`${PRIMARY_ACTION} w-fit`}>
          Open your learning path
        </Link>
      )}
      <ul className="flex flex-col gap-8">
        {recommendations.map((item) => (
          <li key={item.subskill_name} className="flex flex-col gap-3">
            <h3 className="text-[18px] font-semibold text-slate-900">{item.subskill_name}</h3>
            <p className="max-w-[75ch] text-[16px] leading-[1.6] text-slate-700">{item.text}</p>
            {item.programme_id !== null && item.programme_id !== undefined && (
              <MatchedProgramme programmeId={item.programme_id} resultId={resultId} />
            )}
          </li>
        ))}
      </ul>
    </section>
  );
};

const ResultView = ({ result }: { result: ResultDetail }) => (
  <div className="relative flex w-full flex-col items-center gap-16 overflow-hidden px-5 py-16 sm:px-20">
    <Arcs />

    <div className="relative flex w-full flex-col items-center gap-10">
      <h1 className="font-heading text-center text-[28px] font-bold text-slate-950">
        Your results are ready.
      </h1>
      <p className="flex size-[180px] items-center justify-center rounded-full bg-teal-400 text-[36px] font-bold text-teal-900">
        <span className="sr-only">Overall score </span>
        <span>{formatPercent(result.percentage_score)}</span>
      </p>
      <div className="grid w-full max-w-[680px] gap-10 sm:grid-cols-2">
        <SummaryCard title="Your strengths" items={result.strengths} tone="teal" />
        <SummaryCard title="Where to grow" items={result.gaps} tone="orange" />
      </div>
      <DownloadReport resultId={result.result_id} />
      <ChangeBlock
        skillId={result.skill_id}
        skillName={result.skill_name}
        attemptId={result.attempt_id}
      />
      <div className="flex flex-wrap justify-center gap-3">
        <Link to={`/attempts/${result.attempt_id}/review`} className={`${SECONDARY_ACTION} w-fit`}>
          Review your answers
        </Link>
        <Link to={`/tests/${result.test_id}`} className={`${SECONDARY_ACTION} w-fit`}>
          Retake to measure progress
        </Link>
      </div>
    </div>

    <NextSteps
      recommendations={result.recommendations}
      resultId={result.result_id}
      learningPathId={result.learning_path_id}
    />

    <SkillReport result={result} />

    <div className="w-full max-w-[1100px]">
      <ResultSharingPanel target={{ kind: 'skill_test', id: result.result_id }} />
    </div>

    <div className="w-full max-w-[1100px]">
      <DecisionNote benchmark={describeBenchmark(result)} />
    </div>
  </div>
);

const ResultDetails = ({ id }: { id: number }) => {
  const result = useQuery(resultQueries.detail(id));

  return (
    <QueryState
      query={result}
      loadingTitle="Loading your results"
      redirectOnNotFound
      errorClassName="px-5 py-8 sm:px-8"
    >
      {(data) => <ResultView result={data} />}
    </QueryState>
  );
};

export const Report = () => {
  const { reportId } = useParams();
  const id = Number(reportId);

  if (!Number.isInteger(id) || id <= 0) {
    return <Navigate to="/page-not-found" replace />;
  }

  return <ResultDetails key={id} id={id} />;
};
