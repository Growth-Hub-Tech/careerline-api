import { useQuery } from '@tanstack/react-query';
import { useParams } from 'react-router-dom';
import { LuBadgeCheck, LuBan, LuTriangleAlert } from 'react-icons/lu';
import { PageLoader } from '@careerline/ui/Loader';
import { formatLongDate, hasStatus } from '@careerline/shared';
import type { ResultVerification } from '@careerline/shared';
import { sharingQueries } from '../api/assessments';

const Frame = ({ children }: { children: React.ReactNode }) => (
  <div className="flex flex-1 items-start justify-center bg-gray-100 px-5 py-10 sm:py-16">
    <div className="flex w-full max-w-[640px] flex-col gap-6 rounded-2xl bg-white px-6 py-8 sm:px-10">
      {children}
    </div>
  </div>
);

const Fact = ({ label, children }: { label: string; children: React.ReactNode }) => (
  <>
    <dt className="font-medium text-slate-500">{label}</dt>
    <dd>{children}</dd>
  </>
);

const Valid = ({ data }: { data: ResultVerification }) => {
  const skills = data.skills ?? [];
  return (
    <Frame>
      {data.integrity?.signature_valid ? (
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
        {data.assessment_title && (
          <Fact label="Assessment">
            {data.assessment_title}
            {data.version_no ? ` (version ${data.version_no})` : ''}
          </Fact>
        )}
        {skills.length > 0 && (
          <Fact label={skills.length === 1 ? 'Skill' : 'Skills'}>{skills.join(', ')}</Fact>
        )}
        {data.assessed_level && (
          <Fact label="Assessed level">
            <span className="capitalize">{data.assessed_level.toLowerCase()}</span>
          </Fact>
        )}
        {data.percentage_score !== null && data.percentage_score !== undefined && (
          <Fact label="Score">{data.percentage_score}%</Fact>
        )}
        {data.completed_at && <Fact label="Completed">{formatLongDate(data.completed_at)}</Fact>}
        <Fact label="Result number">{data.result_number}</Fact>
        {data.integrity && (
          <Fact label="Signature">
            {data.integrity.algorithm}, scheme {data.integrity.scheme}, issued{' '}
            {formatLongDate(data.integrity.issued_at)}
          </Fact>
        )}
      </dl>
    </Frame>
  );
};

// Public: anyone checks a result number someone shared with them
export const VerifyResult = () => {
  const { resultNumber = '' } = useParams();
  const result = useQuery({ ...sharingQueries.verify(resultNumber), enabled: resultNumber !== '' });

  if (result.isPending) return <PageLoader title="Checking the result" className="flex-1" />;

  if (result.isError) {
    return (
      <Frame>
        <h1 className="page-title">The result could not be checked</h1>
        <p className="text-[15px] text-slate-600">
          {hasStatus(result.error, 429)
            ? 'Too many checks from your network. Try again in a minute.'
            : 'Something went wrong. Try again in a moment.'}
        </p>
      </Frame>
    );
  }

  const data = result.data;
  if (data.status === 'valid') return <Valid data={data} />;
  if (data.status === 'revoked') {
    return (
      <Frame>
        <p className="flex items-center gap-2 text-[15px] font-semibold text-red-700">
          <LuBan size={20} aria-hidden="true" /> Withdrawn
        </p>
        <h1 className="page-title">This result was withdrawn</h1>
        <p className="text-[15px] text-slate-600">
          {data.result_number} was issued by {data.issued_by} but has been withdrawn
          {data.revoked_at ? ` since ${formatLongDate(data.revoked_at)}` : ''}. Do not rely on it.
        </p>
      </Frame>
    );
  }
  return (
    <Frame>
      <h1 className="page-title">No public result has this number</h1>
      <p className="text-[15px] text-slate-600">
        Check {resultNumber} with the person who shared it: the number may be wrong, or the result
        has not been made public.
      </p>
    </Frame>
  );
};
