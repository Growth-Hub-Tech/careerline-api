import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Alert } from '@careerline/ui/Alert';
import { Button } from '@careerline/ui/Button';
import { Checkbox } from '@careerline/ui/Checkbox';
import { ConfirmDialog } from '@careerline/ui/Dialog';
import { QueryState } from '@careerline/ui/PageState';
import { Section } from '@careerline/ui/Section';
import { describeError, formatLongDate } from '@careerline/shared';
import type { ResultSharing } from '@careerline/shared';
import { downloadFile } from '../../../lib/api/download';
import {
  sharingPaths,
  sharingQueries,
  useUpdateSharing,
  type SharingTarget,
} from '../api/assessments';

const REVOKED_BECAUSE: Record<NonNullable<ResultSharing['revoked_reason']>, string> = {
  owner_withdrew: 'You withdrew it',
  disqualified: 'The organisation upheld a disqualification',
  admin: 'CareerLine withdrew it',
};

// Why the public switch is off, or null when it can be used
const lockedBecause = (sharing: ResultSharing): string | null => {
  if (sharing.revoked_at) {
    const why = sharing.revoked_reason ? REVOKED_BECAUSE[sharing.revoked_reason] : 'Withdrawn';
    return `${why} on ${formatLongDate(sharing.revoked_at)}. Anyone who checks the number sees it was withdrawn, and it cannot be made public again.`;
  }
  if (!sharing.can_be_public)
    return 'The organisation that set this assessment does not allow making results public.';
  return null;
};

const Sharing = ({ sharing, target }: { sharing: ResultSharing; target: SharingTarget }) => {
  const update = useUpdateSharing(target);
  const [confirming, setConfirming] = useState(false);
  const [copied, setCopied] = useState(false);
  const [actionError, setActionError] = useState<string>();
  const [downloading, setDownloading] = useState(false);
  const locked = lockedBecause(sharing);

  const copy = async () => {
    setActionError(undefined);
    try {
      await navigator.clipboard.writeText(sharing.verify_url);
      setCopied(true);
    } catch (error) {
      setActionError(describeError(error));
    }
  };

  const download = async () => {
    setActionError(undefined);
    setDownloading(true);
    try {
      await downloadFile(
        sharingPaths(target).image,
        `careerline-${sharing.result_number.toLowerCase()}.png`,
      );
    } catch (error) {
      setActionError(describeError(error));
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
      {locked && <Alert variant={sharing.revoked_at ? 'warning' : 'info'}>{locked}</Alert>}
      <Checkbox
        label="Public: anyone with the link can verify this result"
        checked={sharing.is_public}
        disabled={update.isPending || (locked !== null && !sharing.is_public)}
        onChange={(event) =>
          event.target.checked ? update.mutate({ is_public: true }) : setConfirming(true)
        }
      />
      <Checkbox
        label="Show my score (otherwise only the level)"
        checked={sharing.show_score}
        disabled={update.isPending}
        onChange={(event) => update.mutate({ show_score: event.target.checked })}
      />
      {update.isError && !confirming && (
        <Alert variant="error">{describeError(update.error)}</Alert>
      )}
      {actionError && <Alert variant="error">{actionError}</Alert>}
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
      <ConfirmDialog
        open={confirming}
        title="Withdraw this result for good?"
        description="Anyone who checks the number will see it was withdrawn. You cannot make it public again."
        confirmLabel="Withdraw"
        isPending={update.isPending}
        error={update.error}
        onConfirm={() =>
          update.mutate({ is_public: false }, { onSuccess: () => setConfirming(false) })
        }
        onClose={() => setConfirming(false)}
      />
    </div>
  );
};

// Sharing one finished result: its number, the public switch, the link and the image
export const ResultSharingPanel = ({ target }: { target: SharingTarget }) => {
  const sharing = useQuery(sharingQueries.sharing(target));

  return (
    <Section title="Share this result">
      <QueryState query={sharing} loadingTitle="Loading sharing">
        {(data) => <Sharing sharing={data} target={target} />}
      </QueryState>
    </Section>
  );
};
