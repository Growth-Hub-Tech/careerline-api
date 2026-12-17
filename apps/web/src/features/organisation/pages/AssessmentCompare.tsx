import { useQuery } from '@tanstack/react-query';
import { Link, useParams, useSearchParams } from 'react-router-dom';
import { LINK_CLASS } from '@careerline/ui/Button';
import { QueryState } from '@careerline/ui/PageState';
import { formatPercent } from '@careerline/shared';
import type { CandidateResult } from '@careerline/shared';
import { LEVEL_LABELS } from '../../../lib/tests/catalog';
import { assessmentQueries } from '../api/assessments';
import { compareIds, skillLine } from '../lib/assessments';

const levelLabel = (level: CandidateResult['assessed_level']) =>
  level ? LEVEL_LABELS[level] : '—';

const Comparison = ({ results }: { readonly results: CandidateResult[] }) => {
  const skills = results[0]?.skills ?? [];
  const row = (label: string, cell: (result: CandidateResult) => string) => (
    <tr key={label} className="border-t border-slate-200">
      <th scope="row" className="py-3 pr-4 text-left font-medium text-slate-700">
        {label}
      </th>
      {results.map((result) => (
        <td key={result.attempt_id} className="px-4 py-3 text-slate-950">
          {cell(result)}
        </td>
      ))}
    </tr>
  );

  return (
    <div className="overflow-x-auto">
      <table className="w-full min-w-[560px] text-[15px]">
        <caption className="sr-only">Results side by side</caption>
        <thead>
          <tr>
            <td />
            {results.map((result) => (
              <th key={result.attempt_id} scope="col" className="px-4 py-3 text-left">
                {result.full_name}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {row('Score', (r) => (r.score === null ? '—' : formatPercent(r.score)))}
          {row('Outcome', (r) =>
            r.passed === null ? 'Not scored' : r.passed ? 'Passed' : 'Below pass mark',
          )}
          {row('Level shown', (r) => levelLabel(r.assessed_level))}
          {skills.map((skill) =>
            row(skill.skill_name, (r) => {
              const score = r.skills.find((s) => s.skill_id === skill.skill_id);
              return score ? skillLine(score) : '—';
            }),
          )}
        </tbody>
      </table>
    </div>
  );
};

// Finished results of one version side by side: the facts only, never a ranking or a verdict
export const AssessmentCompare = () => {
  const params = useParams();
  const [search] = useSearchParams();
  const assessmentId = Number(params.assessmentId);
  const query = useQuery(assessmentQueries.compare(assessmentId, compareIds(search.get('ids'))));

  return (
    <div className="flex w-full max-w-[1100px] flex-col gap-8 px-5 py-10 sm:px-20">
      <Link to={`/assessments/${assessmentId}`} className={`w-fit text-[14px] ${LINK_CLASS}`}>
        Back to the assessment
      </Link>
      <div className="flex flex-col gap-2">
        <h1 className="page-title">Compare results</h1>
        <p className="text-[15px] text-slate-600">
          The same version&apos;s questions, side by side. The claimed level is what the candidate
          said before starting; it is never scored.
        </p>
      </div>
      <QueryState query={query} loadingTitle="Loading the results">
        {(results) => <Comparison results={results} />}
      </QueryState>
    </div>
  );
};
