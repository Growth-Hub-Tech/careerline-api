import { useQuery } from '@tanstack/react-query';
import { LineChart } from '@careerline/ui/LineChart';
import { formatDate, formatPoints } from '@careerline/shared';
import { learningQueries } from '../api/learning';

const TREND_TEXT = {
  improving: 'Your score is going up.',
  steady: 'Your score has not changed.',
  declining: 'Your score has gone down: keep working through the path.',
} as const;

// The skill's score at every finished test, oldest first
export const ProgressChart = ({ skillId }: { skillId: number }) => {
  const { data } = useQuery(learningQueries.progress(skillId));
  if (!data) return null;

  return (
    <section aria-labelledby="progress-heading" className="flex flex-col gap-3">
      <h2 id="progress-heading" className="text-[20px] font-bold text-slate-800">
        Your progress in {data.skill_name}
      </h2>
      <p className="text-[15px] text-slate-700">
        {data.trend && data.score_change !== null
          ? `${TREND_TEXT[data.trend]} ${formatPoints(data.score_change)} since your first test.`
          : 'Test again after working through the path to see how you have improved.'}
      </p>
      <LineChart
        title={`Score in ${data.skill_name} per test`}
        data={data.results.map((point) => ({
          label: formatDate(point.completed_at),
          value: point.percentage_score,
        }))}
        format={(value) => `${value}%`}
        valueHeading="Score"
      />
    </section>
  );
};
