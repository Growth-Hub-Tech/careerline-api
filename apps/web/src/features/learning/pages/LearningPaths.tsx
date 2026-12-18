import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { EmptyState } from '@careerline/ui/EmptyState';
import { QueryState } from '@careerline/ui/PageState';
import { ProgressBar } from '@careerline/ui/ProgressBar';
import { PRIMARY_ACTION } from '@careerline/ui/Button';
import { formatDate, type LearningPathSummary } from '@careerline/shared';
import { LEVEL_LABELS } from '../../../lib/tests/catalog';
import { learningQueries } from '../api/learning';
import { STATUS_LABELS } from '../status';

const PathCard = ({ path }: { path: LearningPathSummary }) => (
  <li className="flex flex-col gap-3 rounded-2xl border border-slate-200 bg-white p-5">
    <div className="flex flex-wrap items-baseline justify-between gap-2">
      <Link
        to={`/learning/${path.path_id}`}
        className="rounded-md text-[17px] font-semibold text-indigo-700 underline-offset-2 hover:underline focus-ring"
      >
        {path.skill_name}
      </Link>
      <span className="text-[13px] text-slate-600">{STATUS_LABELS[path.status]}</span>
    </div>
    <p className="text-[14px] text-slate-700">
      {LEVEL_LABELS[path.current_level]} → {LEVEL_LABELS[path.target_level]} · started{' '}
      {formatDate(path.created_at)}
    </p>
    <ProgressBar
      label="Items done"
      value={path.items_done}
      max={path.items_total}
      valueText={`${path.items_done} of ${path.items_total}`}
      showValue
      size="sm"
    />
  </li>
);

const PathList = ({ paths }: { paths: readonly LearningPathSummary[] }) => (
  <div className="flex w-full max-w-[1100px] flex-col gap-8 px-5 py-10 sm:px-20">
    <header className="flex flex-col gap-2">
      <h1 className="page-title">Learning</h1>
      <p className="text-[15px] text-slate-600">
        Each path comes from the weaknesses one of your tests found. Work through it, then test
        again to see your progress.
      </p>
    </header>
    {paths.length === 0 ? (
      <EmptyState
        title="No learning paths yet"
        description="Finish a skill test: the areas you need to work on become a learning path."
        action={
          <Link to="/tests" className={PRIMARY_ACTION}>
            Choose a test
          </Link>
        }
      />
    ) : (
      <ul className="grid gap-4 sm:grid-cols-2">
        {paths.map((path) => (
          <PathCard key={path.path_id} path={path} />
        ))}
      </ul>
    )}
  </div>
);

export const LearningPaths = () => {
  const paths = useQuery(learningQueries.paths());
  return (
    <QueryState query={paths} loadingTitle="Loading your learning paths" errorClassName="px-5 py-8">
      {(list) => <PathList paths={list} />}
    </QueryState>
  );
};
