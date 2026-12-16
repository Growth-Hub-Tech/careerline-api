import { useState } from 'react';
import { Alert } from '@careerline/ui/Alert';
import { Button } from '@careerline/ui/Button';
import { StatusLabel } from '@careerline/ui/StatusLabel';
import { Table } from '@careerline/ui/Table';
import { Textarea } from '@careerline/ui/Textarea';
import { describeError, formatDate } from '@careerline/shared';
import type { IntegrityReport, IntegrityReviewIn } from '@careerline/shared';
import type { Status } from '@careerline/ui/StatusLabel';
import { useReviewIntegrity } from '../../api/assessments';
import { ASSESSMENTS_MANAGE } from '../../lib/assessments';
import { useOrganisationCan } from '../../lib/permissions';

type IntegrityEventRow = IntegrityReport['events'][number];

const INTEGRITY_STATUS: Record<
  IntegrityReport['integrity_status'],
  { readonly label: string; readonly tone: Status }
> = {
  clear: { label: 'Clear', tone: 'success' },
  warned: { label: 'Warned', tone: 'info' },
  flagged: { label: 'Flagged for review', tone: 'warning' },
  disqualified: { label: 'Disqualified', tone: 'error' },
};

const EVENTS: Record<IntegrityEventRow['type'], string> = {
  visibility_hidden: 'Left the assessment tab',
  window_blur: 'Switched to another window',
  fullscreen_exit: 'Left fullscreen',
  copy: 'Copied',
  paste: 'Pasted',
  cut: 'Cut',
  camera_unavailable: 'Camera unavailable',
  camera_check_passed: 'Camera check passed',
  interruption: 'Reopened after an interruption',
};

const browserOf = ({ meta }: IntegrityEventRow) =>
  [
    meta.browser && `${meta.browser} ${meta.browser_version ?? ''}`.trim(),
    meta.os,
    meta.device_type,
  ]
    .filter(Boolean)
    .join(' · ') || '—';

const COLUMNS = [
  {
    key: 'time',
    header: 'Time',
    render: (row: IntegrityEventRow) => formatDate(row.server_ts, { withTime: true }),
  },
  { key: 'event', header: 'Event', render: (row: IntegrityEventRow) => EVENTS[row.type] },
  {
    key: 'count',
    header: 'Count',
    align: 'right' as const,
    render: (row: IntegrityEventRow) => row.count_in_attempt || '—',
  },
  {
    key: 'warning',
    header: 'Warned',
    render: (row: IntegrityEventRow) => (row.warning_issued ? 'Yes' : 'No'),
  },
  {
    key: 'status',
    header: 'Changed status',
    render: (row: IntegrityEventRow) => (row.affected_status ? 'Yes' : 'No'),
  },
  { key: 'browser', header: 'Browser', render: browserOf },
];

const ReviewForm = ({
  assessmentId,
  attemptId,
  canDisqualify,
}: {
  assessmentId: number;
  attemptId: number;
  canDisqualify: boolean;
}) => {
  const review = useReviewIntegrity(assessmentId, attemptId);
  const [outcome, setOutcome] = useState<IntegrityReviewIn['outcome']>('cleared');
  const [note, setNote] = useState('');

  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        review.mutate({ outcome, note: note.trim() }, { onSuccess: () => setNote('') });
      }}
    >
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-[14px] font-medium text-slate-950">Your decision</legend>
        {(
          [
            ['cleared', 'Cleared: the events do not change how I read this result'],
            [
              'upheld',
              canDisqualify
                ? 'Upheld: this disqualifies the attempt'
                : 'Upheld: keep the flag on this result',
            ],
          ] as const
        ).map(([value, label]) => (
          <label key={value} className="flex items-center gap-2 text-[14px] text-slate-700">
            <input
              type="radio"
              name={`integrity-${attemptId}`}
              value={value}
              checked={outcome === value}
              onChange={() => setOutcome(value)}
              className="size-4 accent-indigo-600 focus-ring"
            />
            {label}
          </label>
        ))}
      </fieldset>
      <Textarea
        label="Why"
        hint="Kept with the result. Describe what you checked."
        rows={3}
        maxLength={2000}
        required
        value={note}
        onChange={(event) => setNote(event.target.value)}
      />
      {review.isError && <Alert variant="error">{describeError(review.error)}</Alert>}
      <Button
        type="submit"
        fullWidth={false}
        className="self-start"
        disabled={!note.trim()}
        isLoading={review.isPending}
      >
        Save the review
      </Button>
    </form>
  );
};

interface IntegrityPanelProps {
  readonly integrity: IntegrityReport;
  readonly assessmentId: number;
  readonly attemptId: number;
  readonly finished: boolean;
}

// The monitoring timeline: evidence for a person to review, never proof on its own
export const IntegrityPanel = ({
  integrity,
  assessmentId,
  attemptId,
  finished,
}: IntegrityPanelProps) => {
  const canManage = useOrganisationCan(ASSESSMENTS_MANAGE);
  const status = INTEGRITY_STATUS[integrity.integrity_status];

  if (!integrity.policy) {
    return (
      <p className="text-[15px] text-slate-600">
        This attempt was not monitored: the candidate did not consent to monitoring.
      </p>
    );
  }

  return (
    <div className="flex flex-col gap-4">
      <div className="flex flex-wrap items-center gap-3">
        <StatusLabel status={status.tone}>{status.label}</StatusLabel>
        <span className="text-[14px] text-slate-600">
          {integrity.warnings_count} warning{integrity.warnings_count === 1 ? '' : 's'} shown
          {integrity.consented_at && ` · consented ${formatDate(integrity.consented_at)}`}
        </span>
      </div>
      <Alert variant="info" title={integrity.notice}>
        A browser cannot see other devices, screenshots or other programs, and a tab switch can have
        an innocent reason. Read these events with the answers before deciding anything.
      </Alert>

      <Table
        caption="Monitoring events"
        columns={COLUMNS}
        rows={integrity.events}
        getRowKey={(row) => `${row.client_ts}-${row.server_ts}-${row.type}`}
        empty="No events were recorded."
      />

      {integrity.review_outcome && (
        <p className="text-[14px] text-slate-700">
          Reviewed {integrity.reviewed_at && formatDate(integrity.reviewed_at)}:{' '}
          <strong>{integrity.review_outcome === 'cleared' ? 'cleared' : 'upheld'}</strong>.{' '}
          {integrity.review_note}
        </p>
      )}
      {canManage &&
        finished &&
        (integrity.integrity_status !== 'clear' || integrity.review_outcome) && (
          <ReviewForm
            assessmentId={assessmentId}
            attemptId={attemptId}
            canDisqualify={integrity.policy.thresholds?.action === 'disqualify'}
          />
        )}
    </div>
  );
};
