import { useQuery } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import { Alert } from '@careerline/ui/Alert';
import { Checkbox } from '@careerline/ui/Checkbox';
import { QueryState } from '@careerline/ui/PageState';
import { ProgressBar } from '@careerline/ui/ProgressBar';
import { Select } from '@careerline/ui/Select';
import { PRIMARY_ACTION, SECONDARY_ACTION } from '@careerline/ui/Button';
import {
  describeError,
  formatDate,
  formatPoints,
  type LearningPath,
  type LearningPathItem,
  type LevelName,
} from '@careerline/shared';
import { LEVEL_LABELS } from '../../../lib/tests/catalog';
import { learningQueries, useSetItemDone, useSetTarget } from '../api/learning';
import { ProgressChart } from '../components/ProgressChart';
import { STATUS_LABELS } from '../status';

const KIND_LABELS: Record<LearningPathItem['kind'], string> = {
  foundation: 'Foundations first',
  gap: 'To strengthen',
};

const List = ({ title, lines }: { title: string; lines: readonly string[] }) =>
  lines.length === 0 ? null : (
    <div className="flex flex-col gap-1">
      <h4 className="text-[14px] font-semibold text-slate-800">{title}</h4>
      <ul className="list-disc pl-5 text-[14px] leading-[1.6] text-slate-700">
        {lines.map((line) => (
          <li key={line}>{line}</li>
        ))}
      </ul>
    </div>
  );

const Item = ({ path, item }: { path: LearningPath; item: LearningPathItem }) => {
  const setDone = useSetItemDone(path.path_id);
  const open = path.status === 'active';
  return (
    <li className="flex flex-col gap-4 rounded-2xl border border-slate-200 bg-white p-5">
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h3 className="text-[17px] font-semibold text-slate-900">{item.subskill_name}</h3>
        <span className="text-[13px] text-slate-600">
          {KIND_LABELS[item.kind]} · {item.score_at_start}% on the test
        </span>
      </div>
      <List title="Learning objectives" lines={item.objectives} />
      <List title="Topics to study" lines={item.topics} />
      <List title="Practical exercises" lines={item.exercises} />
      <div className="flex flex-col gap-1 text-[14px] text-slate-700">
        <p>
          <span className="font-semibold text-slate-800">Project: </span>
          {item.project}
        </p>
        <p>
          <span className="font-semibold text-slate-800">Checkpoint: </span>
          {item.checkpoint}
        </p>
      </div>
      <Checkbox
        label={item.done ? `Done on ${formatDate(item.done_at)}` : 'Mark as done'}
        checked={item.done}
        disabled={!open || setDone.isPending}
        onChange={(event) => setDone.mutate({ itemId: item.item_id, done: event.target.checked })}
      />
      {setDone.isError && <Alert variant="error">{describeError(setDone.error)}</Alert>}
    </li>
  );
};

const LEVEL_OPTIONS = (Object.keys(LEVEL_LABELS) as LevelName[]).map((level) => ({
  value: level,
  label: LEVEL_LABELS[level],
}));

const Target = ({ path }: { path: LearningPath }) => {
  const setTarget = useSetTarget(path.path_id);
  return (
    <div className="flex max-w-xs flex-col gap-2">
      <Select
        label="Level you are aiming for"
        options={LEVEL_OPTIONS}
        value={path.target_level}
        disabled={path.status !== 'active' || setTarget.isPending}
        onChange={(event) => setTarget.mutate({ target_level: event.target.value as LevelName })}
      />
      {setTarget.isError && <Alert variant="error">{describeError(setTarget.error)}</Alert>}
    </div>
  );
};

const Reassessment = ({ path }: { path: LearningPath }) => {
  if (path.reassessment_score !== null && path.score_change !== null) {
    return (
      <p className="text-[15px] text-slate-700">
        Retested: {path.score_at_start}% → {path.reassessment_score}% (
        {formatPoints(path.score_change)}).{' '}
        {path.reassessment_result_id !== null && (
          <Link
            to={`/reports/${path.reassessment_result_id}`}
            className="font-medium text-indigo-700 underline-offset-2 hover:underline focus-ring"
          >
            See the new result
          </Link>
        )}
      </p>
    );
  }
  return (
    <div className="flex flex-wrap items-center gap-3">
      <Link
        to={`/tests/${path.test_id}`}
        className={`${path.ready_to_reassess ? PRIMARY_ACTION : SECONDARY_ACTION} w-fit`}
      >
        Retake the test
      </Link>
      <span className="text-[14px] text-slate-600">
        {path.ready_to_reassess
          ? 'You are ready to measure your progress.'
          : `Suggested after ${formatDate(path.reassess_after)}, or once every item is done.`}
      </span>
    </div>
  );
};

const PathView = ({ path }: { path: LearningPath }) => (
  <div className="flex w-full max-w-[1100px] flex-col gap-8 px-5 py-10 sm:px-20">
    <header className="flex flex-col gap-2">
      <Link
        to="/learning"
        className="w-fit rounded-md text-[14px] text-indigo-700 underline-offset-2 hover:underline focus-ring"
      >
        All learning paths
      </Link>
      <h1 className="page-title">{path.skill_name} learning path</h1>
      <p className="text-[15px] text-slate-700">
        {STATUS_LABELS[path.status]} · from your test on {formatDate(path.created_at)} (
        {path.score_at_start}%, {LEVEL_LABELS[path.current_level]}) towards{' '}
        {LEVEL_LABELS[path.target_level]}.
      </p>
    </header>
    <ProgressBar
      label="Items done"
      value={path.items_done}
      max={path.items_total}
      valueText={`${path.items_done} of ${path.items_total}`}
      showValue
    />
    <Target path={path} />
    <Reassessment path={path} />
    <ul className="flex flex-col gap-4">
      {path.items.map((item) => (
        <Item key={item.item_id} path={path} item={item} />
      ))}
    </ul>
    <ProgressChart skillId={path.skill_id} />
  </div>
);

export const LearningPathDetail = () => {
  const pathId = Number(useParams().pathId);
  const path = useQuery(learningQueries.path(pathId));
  return (
    <QueryState
      query={path}
      loadingTitle="Loading your learning path"
      redirectOnNotFound
      errorClassName="px-5 py-8"
    >
      {(data) => <PathView path={data} />}
    </QueryState>
  );
};
