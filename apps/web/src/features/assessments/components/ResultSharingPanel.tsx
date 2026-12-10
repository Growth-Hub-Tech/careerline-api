import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Alert } from '@careerline/ui/Alert';
import { Button } from '@careerline/ui/Button';
import { Checkbox } from '@careerline/ui/Checkbox';
import { QueryState } from '@careerline/ui/PageState';
import { Section } from '@careerline/ui/Section';
import { API_ROUTES, describeError } from '@careerline/shared';
import type { ResultSharing } from '@careerline/shared';
import { downloadFile } from '../../../lib/api/download';
import { sharingQueries, useUpdateSharing } from '../api/assessments';

const Sharing = ({ sharing }: { sharing: ResultSharing }) => {
  const update = useUpdateSharing(sharing.result_id);
  const [copied, setCopied] = useState(false);
  const [downloadError, setDownloadError] = useState<string>();
  const [downloading, setDownloading] = useState(false);

  const copy = async () => {
    await navigator.clipboard.writeText(sharing.verify_url);
    setCopied(true);
  };

  const download = async () => {
    setDownloadError(undefined);
    setDownloading(true);
    try {
      await downloadFile(
        API_ROUTES.results.image(sharing.result_id),
        `careerline-${sharing.result_number.toLowerCase()}.png`,
      );
    } catch (error) {
      setDownloadError(describeError(error));
    } finally {
      setDownloading(false);
    }
  };

  return (
    <div className="flex flex-col gap-4">
      <p className="text-[15px] text-slate-600">
        Result number <strong className="text-slate-800">{sharing.result_number}</strong>. Anyone
        with the link can check it is genuine once you make it public.
      </p>
      <Checkbox
        label="Public: anyone with the link can verify this result"
        checked={sharing.is_public}
        disabled={update.isPending}
        onChange={(event) => update.mutate({ is_public: event.target.checked })}
      />
      <Checkbox
        label="Show my score (otherwise only the level)"
        checked={sharing.show_score}
        disabled={update.isPending}
        onChange={(event) => update.mutate({ show_score: event.target.checked })}
      />
      {update.isError && <Alert variant="error">{describeError(update.error)}</Alert>}
      {downloadError && <Alert variant="error">{downloadError}</Alert>}
      <div className="flex flex-wrap gap-3">
        <Button
          fullWidth={false}
          variant="secondary"
          disabled={!sharing.is_public}
          onClick={() => void copy()}
        >
          {copied ? 'Link copied' : 'Copy verification link'}
        </Button>
        <Button
          fullWidth={false}
          variant="transparent"
          border="solid"
          isLoading={downloading}
          onClick={() => void download()}
        >
          Download as image
        </Button>
      </div>
      {sharing.is_public && (
        <p className="text-[13px] break-all text-slate-500">{sharing.verify_url}</p>
      )}
    </div>
  );
};

// Sharing one finished skill test: its number, the public switch, the link and the image
export const ResultSharingPanel = ({ resultId }: { resultId: number }) => {
  const sharing = useQuery(sharingQueries.sharing(resultId));

  return (
    <Section title="Share this result">
      <QueryState query={sharing} loadingTitle="Loading sharing">
        {(data) => <Sharing sharing={data} />}
      </QueryState>
    </Section>
  );
};
