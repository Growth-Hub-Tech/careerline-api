import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import { LuCheck, LuX } from 'react-icons/lu';
import { Alert } from '@careerline/ui/Alert';
import { Button, LINK_CLASS } from '@careerline/ui/Button';
import { QueryState } from '@careerline/ui/PageState';
import { Section } from '@careerline/ui/Section';
import { StatusLabel } from '@careerline/ui/StatusLabel';
import { Textarea } from '@careerline/ui/Textarea';
import { describeError, formatDate, formatPercent } from '@careerline/shared';
import type { CandidateResultDetail } from '@careerline/shared';
import { LEVEL_LABELS } from '../../../lib/tests/catalog';
import { assessmentQueries, useMakeAiReport, useReviewReport } from '../api/assessments';
import { IntegrityPanel } from '../components/assessments/IntegrityPanel';
import { ASSESSMENTS_MANAGE, DIFFICULTIES, skillLine } from '../lib/assessments';
import { useOrganisationCan } from '../lib/permissions';

type Report = NonNullable<CandidateResultDetail['ai_report']>;
type Insights = Report['strengths'];
type Answered = CandidateResultDetail['questions'][number];

const UNSCORED: Record<string, string> = {
  pending_evaluation:
    'Written answers are being marked by AI against your rubric. The score follows.',
  failed:
    'A written answer could not be marked, so this result has no score. Read the answers below.',
};

// What the candidate wrote, as plain text (a structured answer field by field)
const writtenText = (response: Answered['response']) => {
  if (!response) return '';
  if (typeof response.text === 'string') return response.text;
  if (typeof response.code === 'string') return response.code;
  const fields = response.fields as Record<string, string> | undefined;
  return Object.entries(fields ?? {})
    .map(([name, value]) => `${name}: ${value}`)
    .join('\n');
};

const WrittenAnswer = ({ question }: { readonly question: Answered }) => {
  const evaluation = question.evaluation;
  const text = writtenText(question.response);
  return (
    <div className="flex flex-col gap-2 pl-6 text-[14px]">
      <p
        className={`rounded-md bg-slate-50 px-3 py-2 whitespace-pre-wrap text-slate-800 ${
          question.format === 'code' ? 'font-mono' : ''
        }`}
      >
        {text || 'No answer'}
      </p>
      {evaluation?.status === 'pending' && <p className="text-slate-600">Being marked…</p>}
      {evaluation?.status === 'failed' && (
        <p className="text-red-700">The AI could not mark this answer.</p>
      )}
      {evaluation?.status === 'graded' && (
        <div className="flex flex-col gap-1">
          <p className="text-slate-600">
            Marked by AI against your rubric (evidence for review, not a verdict):{' '}
            {Math.round((question.points_share ?? 0) * 100)}% of the points
          </p>
          <ul className="flex flex-col gap-1">
            {(evaluation.criteria ?? []).map((criterion) => (
              <li key={criterion.id} className="flex items-start gap-2 text-slate-800">
                {criterion.met ? (
                  <LuCheck aria-label="Met" className="mt-1 shrink-0 text-green-700" />
                ) : (
                  <LuX aria-label="Not met" className="mt-1 shrink-0 text-red-700" />
                )}
                <span>
                  {criterion.points} {criterion.points === 1 ? 'point' : 'points'}
                  {criterion.evidence ? ` · ${criterion.evidence}` : ''}
                </span>
              </li>
            ))}
          </ul>
          {evaluation.feedback && <p className="text-slate-600">{evaluation.feedback}</p>}
        </div>
      )}
    </div>
  );
};

interface ResultProps {
  readonly result: CandidateResultDetail;
  readonly assessmentId: number;
}

const MAX_NOTE = 2000;

// A team member's note on the report: who checked it and what they found
const ReportReview = ({
  report,
  assessmentId,
  attemptId,
}: {
  readonly report: Report;
  readonly assessmentId: number;
  readonly attemptId: number;
}) => {
  const review = useReviewReport(assessmentId, attemptId);
  const canManage = useOrganisationCan(ASSESSMENTS_MANAGE);
  const [note, setNote] = useState(report.review?.note ?? '');

  return (
    <div className="flex flex-col gap-3 border-t border-slate-200 pt-4">
      {report.review && (
        <p className="text-[14px] text-slate-700">
          Reviewed {formatDate(report.review.reviewed_at)}: {report.review.note}
        </p>
      )}
      {canManage && (
        <form
          className="flex flex-col gap-3"
          onSubmit={(event) => {
            event.preventDefault();
            review.mutate({ note: note.trim() });
          }}
        >
          <Textarea
            label="Your review of this report"
            value={note}
            maxLength={MAX_NOTE}
            onChange={(event) => setNote(event.target.value)}
          />
          {review.error && <Alert variant="error">{describeError(review.error)}</Alert>}
          <Button
            type="submit"
            variant="secondary"
            className="w-fit"
            disabled={!note.trim()}
            isLoading={review.isPending}
          >
            Save the review
          </Button>
        </form>
      )}
    </div>
  );
};

const AiReport = ({ result, assessmentId }: ResultProps) => {
  const make = useMakeAiReport(assessmentId, result.attempt_id);
  const canManage = useOrganisationCan(ASSESSMENTS_MANAGE);
  const report = result.ai_report;

  if (!report) {
    return (
      <div className="flex flex-col gap-3">
        <p className="text-[15px] text-slate-600">
          An AI summary of this result, built only from the scores and answers below. It is written
          once the result is scored, when your organisation&apos;s AI allowance allows. It
          describes; it never recommends hiring or rejecting anyone, and never changes the result.
        </p>
        {make.error && <Alert variant="error">{describeError(make.error)}</Alert>}
        {canManage && result.status === 'submitted' && result.score !== null && (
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
      {insights('Weaknesses', report.weaknesses ?? [])}
      {insights('Areas to develop', report.development_areas)}
      {insights('Learning recommendations', report.recommendations ?? [])}
      <p className="text-[13px] text-slate-600">
        Written {formatDate(report.generated_at)} by {report.model}
      </p>
      <ReportReview
        key={report.generated_at}
        report={report}
        assessmentId={assessmentId}
        attemptId={result.attempt_id}
      />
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

    <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
      {[
        ['Score', result.score === null ? '—' : formatPercent(result.score)],
        [
          'Outcome',
          result.status === 'in_progress'
            ? 'In progress'
            : result.score === null
              ? 'Not scored yet'
              : result.passed
                ? `Passed (pass mark ${result.passing_score}%)`
                : `Below the ${result.passing_score}% pass mark`,
        ],
        ['Level tested', LEVEL_LABELS[result.expected_level]],
        ['Level shown', result.assessed_level ? LEVEL_LABELS[result.assessed_level] : '—'],
      ].map(([label, value]) => (
        <div key={label} className="rounded-lg border border-slate-200 p-4">
          <p className="text-[13px] text-slate-600">{label}</p>
          <p className="text-[18px] font-semibold text-slate-950">{value}</p>
        </div>
      ))}
    </div>

    {result.evaluation_status && UNSCORED[result.evaluation_status] && (
      <Alert variant={result.evaluation_status === 'failed' ? 'error' : 'info'}>
        {UNSCORED[result.evaluation_status]}
      </Alert>
    )}

    <Section title="By skill">
      <ul className="flex flex-col gap-2 text-[15px]">
        {result.skills.map((skill) => (
          <li key={skill.skill_id} className="flex justify-between gap-4">
            <span>{skill.skill_name}</span>
            <span>
              {skill.correct} of {skill.total} · {skillLine(skill)}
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

    {result.integrity && (
      <Section title="Monitoring">
        <IntegrityPanel
          integrity={result.integrity}
          assessmentId={assessmentId}
          attemptId={result.attempt_id}
          finished={result.status === 'submitted'}
        />
      </Section>
    )}

    <Section title="AI summary">
      <AiReport result={result} assessmentId={assessmentId} />
    </Section>

    <Section title="Answers">
      <ol className="flex flex-col gap-4">
        {result.questions.map((question) => (
          <li key={question.question_id} className="flex flex-col gap-2">
            <p className="flex items-start gap-2 text-[15px] font-medium text-slate-950">
              {question.evaluation?.status === 'pending' ||
              question.evaluation?.status === 'failed' ? (
                <span className="w-4 shrink-0" />
              ) : question.is_correct ? (
                <LuCheck aria-label="Right" className="mt-1 shrink-0 text-green-700" />
              ) : (
                <LuX aria-label="Wrong" className="mt-1 shrink-0 text-red-700" />
              )}
              {question.position}. {question.prompt}
            </p>
            {question.options.length > 0 ? (
              <ul className="flex flex-col gap-1 pl-6 text-[14px]">
                {question.options.map((option, index) => (
                  <li key={`${index}-${option}`} className="text-slate-800">
                    {option}
                    {question.correct.includes(index) && ' · right answer'}
                    {question.selected.includes(index) && ' · chosen'}
                  </li>
                ))}
              </ul>
            ) : (
              <WrittenAnswer question={question} />
            )}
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
