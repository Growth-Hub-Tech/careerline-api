import { useQuery } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import { LuCheck, LuX } from 'react-icons/lu';
import { Alert } from '@careerline/ui/Alert';
import { Button, LINK_CLASS } from '@careerline/ui/Button';
import { QueryState } from '@careerline/ui/PageState';
import { Section } from '@careerline/ui/Section';
import { StatusLabel } from '@careerline/ui/StatusLabel';
import { describeError, formatDate, formatPercent } from '@careerline/shared';
import type { CandidateResultDetail } from '@careerline/shared';
import { LEVEL_LABELS } from '../../../lib/tests/catalog';
import { assessmentQueries, useMakeAiReport } from '../api/assessments';
import { ASSESSMENTS_MANAGE, DIFFICULTIES } from '../lib/assessments';
import { useOrganisationCan } from '../lib/permissions';

type Insights = NonNullable<CandidateResultDetail['ai_report']>['strengths'];

interface ResultProps {
  readonly result: CandidateResultDetail;
  readonly assessmentId: number;
}

const AiReport = ({ result, assessmentId }: ResultProps) => {
  const make = useMakeAiReport(assessmentId, result.attempt_id);
  const canManage = useOrganisationCan(ASSESSMENTS_MANAGE);
  const report = result.ai_report;

  if (!report) {
    return (
      <div className="flex flex-col gap-3">
        <p className="text-[15px] text-slate-600">
          An AI summary of this result, built only from the scores below. It describes; it never
          recommends hiring or rejecting anyone.
        </p>
        {make.error && <Alert variant="error">{describeError(make.error)}</Alert>}
        {canManage && result.status === 'submitted' && (
          <Button className="w-fit" isLoading={make.isPending} onClick={() => make.mutate()}>
            Write the AI summary
          </Button>
        )}
      </div>
    );
  }

  const insights = (title: string, items: Insights) =>
    items.length > 0 && (
      <div className="flex flex-col gap-2">
        <h3 className="text-[15px] font-semibold text-slate-950">{title}</h3>
        <ul className="flex list-disc flex-col gap-2 pl-5 text-[15px]">
          {items.map((item) => (
            <li key={item.text}>
              {item.text} <span className="text-[13px] text-slate-600">({item.evidence})</span>
            </li>
          ))}
        </ul>
      </div>
    );

  return (
    <div className="flex flex-col gap-4">
      <StatusLabel status="info">AI-generated · check it against the scores</StatusLabel>
      <p className="text-[15px] text-slate-950">{report.summary}</p>
      {insights('Strengths', report.strengths)}
      {insights('Areas to develop', report.development_areas)}
      <p className="text-[13px] text-slate-600">
        Written {formatDate(report.generated_at)} by {report.model}
      </p>
    </div>
  );
};

const Result = ({ result, assessmentId }: ResultProps) => (
  <>
    <div className="flex flex-col gap-2">
      <h1 className="page-title">{result.full_name}</h1>
      <p className="text-[15px] text-slate-600">
        {result.email} · {result.assessment_name} version {result.version_no}
      </p>
    </div>

    <div className="grid gap-4 sm:grid-cols-3">
      {[
        ['Score', result.score === null ? '—' : formatPercent(result.score)],
        [
          'Outcome',
          result.status === 'in_progress'
            ? 'In progress'
            : result.passed
              ? `Passed (pass mark ${result.passing_score}%)`
              : `Below the ${result.passing_score}% pass mark`,
        ],
        ['Level tested', LEVEL_LABELS[result.expected_level]],
      ].map(([label, value]) => (
        <div key={label} className="rounded-lg border border-slate-200 p-4">
          <p className="text-[13px] text-slate-600">{label}</p>
          <p className="text-[18px] font-semibold text-slate-950">{value}</p>
        </div>
      ))}
    </div>

    <Section title="By skill">
      <ul className="flex flex-col gap-2 text-[15px]">
        {result.skills.map((skill) => (
          <li key={skill.skill_id} className="flex justify-between gap-4">
            <span>{skill.skill_name}</span>
            <span>
              {skill.correct} of {skill.total} ({Math.round(skill.percentage)}%)
            </span>
          </li>
        ))}
      </ul>
      {(result.strengths.length > 0 || result.gaps.length > 0) && (
        <p className="mt-4 text-[14px] text-slate-600">
          {result.strengths.length > 0 && `Strong in ${result.strengths.join(', ')}. `}
          {result.gaps.length > 0 && `Needs work in ${result.gaps.join(', ')}.`}
        </p>
      )}
    </Section>

    <Section title="By difficulty">
      <ul className="flex flex-col gap-2 text-[15px]">
        {Object.entries(result.difficulty).map(([level, score]) => (
          <li key={level} className="flex justify-between gap-4">
            <span>{DIFFICULTIES[level as keyof typeof DIFFICULTIES] ?? level}</span>
            <span>
              {score.correct} of {score.total} ({Math.round(score.percentage)}%)
            </span>
          </li>
        ))}
      </ul>
    </Section>

    <Section title="AI summary">
      <AiReport result={result} assessmentId={assessmentId} />
    </Section>

    <Section title="Answers">
      <ol className="flex flex-col gap-4">
        {result.questions.map((question) => (
          <li key={question.question_id} className="flex flex-col gap-2">
            <p className="flex items-start gap-2 text-[15px] font-medium text-slate-950">
              {question.is_correct ? (
                <LuCheck aria-label="Right" className="mt-1 shrink-0 text-green-700" />
              ) : (
                <LuX aria-label="Wrong" className="mt-1 shrink-0 text-red-700" />
              )}
              {question.position}. {question.prompt}
            </p>
            <ul className="flex flex-col gap-1 pl-6 text-[14px]">
              {question.options.map((option, index) => (
                <li key={`${index}-${option}`} className="text-slate-800">
                  {option}
                  {question.correct.includes(index) && ' · right answer'}
                  {question.selected.includes(index) && ' · chosen'}
                </li>
              ))}
            </ul>
          </li>
        ))}
      </ol>
    </Section>
  </>
);

export const AssessmentResult = () => {
  const params = useParams();
  const assessmentId = Number(params.assessmentId);
  const query = useQuery(assessmentQueries.result(assessmentId, Number(params.attemptId)));

  return (
    <div className="flex w-full max-w-[1000px] flex-col gap-8 px-5 py-10 sm:px-20">
      <Link to={`/assessments/${assessmentId}`} className={`w-fit text-[14px] ${LINK_CLASS}`}>
        Back to the assessment
      </Link>
      <QueryState query={query} loadingTitle="Loading the result" redirectOnNotFound>
        {(result) => <Result result={result} assessmentId={assessmentId} />}
      </QueryState>
    </div>
  );
};
