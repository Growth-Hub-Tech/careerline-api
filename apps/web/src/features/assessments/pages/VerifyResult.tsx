import { useQuery } from '@tanstack/react-query';
import { useParams } from 'react-router-dom';
import { LuBadgeCheck, LuTriangleAlert } from 'react-icons/lu';
import { PageLoader } from '@careerline/ui/Loader';
import { formatLongDate, hasStatus } from '@careerline/shared';
import { sharingQueries } from '../api/assessments';

const Frame = ({ children }: { children: React.ReactNode }) => (
  <div className="flex flex-1 items-start justify-center bg-gray-100 px-5 py-10 sm:py-16">
    <div className="flex w-full max-w-[640px] flex-col gap-6 rounded-2xl bg-white px-6 py-8 sm:px-10">
      {children}
    </div>
  </div>
);

// Public: anyone checks a result number someone shared with them
export const VerifyResult = () => {
  const { resultNumber = '' } = useParams();
  const result = useQuery({ ...sharingQueries.verify(resultNumber), enabled: resultNumber !== '' });

  if (result.isPending) return <PageLoader title="Checking the result" className="flex-1" />;

  if (result.isError || !result.data) {
    return (
      <Frame>
        <h1 className="page-title">No public result has this number</h1>
        <p className="text-[15px] text-slate-600">
          {hasStatus(result.error, 429)
            ? 'Too many checks from your network. Try again in a minute.'
            : `Check ${resultNumber} with the person who shared it: the number may be wrong, or they have made the result private.`}
        </p>
      </Frame>
    );
  }

  const data = result.data;
  return (
    <Frame>
      {data.signature_valid ? (
        <p className="flex items-center gap-2 text-[15px] font-semibold text-teal-700">
          <LuBadgeCheck size={20} aria-hidden="true" /> Verified by {data.issued_by}
        </p>
      ) : (
        <p className="flex items-center gap-2 text-[15px] font-semibold text-red-700">
          <LuTriangleAlert size={20} aria-hidden="true" /> This record no longer matches what was
          issued. Do not rely on it.
        </p>
      )}
      <h1 className="page-title">{data.holder_name}</h1>
      <dl className="grid grid-cols-[auto_1fr] gap-x-6 gap-y-3 text-[15px] text-slate-700">
        <dt className="font-medium text-slate-500">Skill</dt>
        <dd>{data.skill_name}</dd>
        <dt className="font-medium text-slate-500">Assessed level</dt>
        <dd className="capitalize">{data.level.toLowerCase()}</dd>
        {data.percentage_score !== null && (
          <>
            <dt className="font-medium text-slate-500">Score</dt>
            <dd>{data.percentage_score}%</dd>
          </>
        )}
        <dt className="font-medium text-slate-500">Completed</dt>
        <dd>{formatLongDate(data.completed_at)}</dd>
        <dt className="font-medium text-slate-500">Result number</dt>
        <dd>{data.result_number}</dd>
      </dl>
    </Frame>
  );
};
