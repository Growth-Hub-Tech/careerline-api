import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import * as z from 'zod';
import { Alert } from '@careerline/ui/Alert';
import { Button } from '@careerline/ui/Button';
import { Dialog } from '@careerline/ui/Dialog';
import { QueryState } from '@careerline/ui/PageState';
import { Section } from '@careerline/ui/Section';
import { Select } from '@careerline/ui/Select';
import { StatusLabel } from '@careerline/ui/StatusLabel';
import { Table, type TableColumn } from '@careerline/ui/Table';
import { TextField } from '@careerline/ui/TextField';
import { Textarea } from '@careerline/ui/Textarea';
import { describeError, formatDate } from '@careerline/shared';
import { ErrorWithBilling } from '../ErrorWithBilling';
import type { Invitation, NoticeSummary, OrgAssessmentDetail } from '@careerline/shared';
import { parseInvitees } from '@careerline/validation';
import {
  assessmentQueries,
  batchQueries,
  useChangeDeadline,
  useInviteToAssessment,
  useQueueInvitations,
  useRemindInvitation,
  useResendInvitation,
  useRevokeAssessmentInvitation,
} from '../../api/assessments';
import { ASSESSMENTS_MANAGE } from '../../lib/assessments';
import { INVITATION_STAGE, INVITATION_STATUS, OPEN_STAGES } from '../../lib/invitations';
import { useOrganisationCan } from '../../lib/permissions';
import { AccommodationDialog } from './AccommodationDialog';

const EXPIRY_OPTIONS = [3, 7, 14, 30].map((days) => ({
  value: String(days),
  label: `${days} days`,
}));

const inviteSchema = z.object({
  fullName: z.string().trim().min(1, 'Enter their name').max(120, 'Use 120 characters or fewer'),
  email: z.email('Enter a valid email address'),
  expiresInDays: z.string(),
});
type InviteValues = z.infer<typeof inviteSchema>;

const BULK_EXPIRY_DAYS = 7;

const OPEN: readonly Invitation['status'][] = ['sent', 'expired'];

const CopyLink = ({ url }: { readonly url: string }) => {
  const [copied, setCopied] = useState(false);
  return (
    <Button
      variant="transparent"
      onClick={async () => {
        await navigator.clipboard.writeText(url);
        setCopied(true);
      }}
    >
      {copied ? 'Copied' : 'Copy link'}
    </Button>
  );
};

const InviteOne = ({ assessmentId }: { readonly assessmentId: number }) => {
  const invite = useInviteToAssessment(assessmentId);
  const [sent, setSent] = useState<Invitation>();
  const {
    register,
    handleSubmit,
    reset,
    formState: { errors },
  } = useForm<InviteValues>({
    resolver: zodResolver(inviteSchema),
    defaultValues: { fullName: '', email: '', expiresInDays: '7' },
  });

  const submit = handleSubmit((values) => {
    setSent(undefined);
    invite.mutate(
      {
        full_name: values.fullName,
        email: values.email,
        expires_in_days: Number(values.expiresInDays),
      },
      {
        onSuccess: (invitation) => {
          setSent(invitation);
          reset();
        },
      },
    );
  });

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      <div className="grid gap-4 sm:grid-cols-3">
        <TextField label="Full name" {...register('fullName')} error={errors.fullName?.message} />
        <TextField
          label="Email"
          type="email"
          {...register('email')}
          error={errors.email?.message}
        />
        <Select label="Link works for" options={EXPIRY_OPTIONS} {...register('expiresInDays')} />
      </div>
      {invite.error && <ErrorWithBilling error={invite.error} />}
      {sent?.invite_url && (
        <Alert variant="success">
          Invitation ready for {sent.email}. CareerLine sends no email: share this link with them.{' '}
          <CopyLink url={sent.invite_url} />
        </Alert>
      )}
      <Button type="submit" className="w-fit" isLoading={invite.isPending}>
        Create invitation
      </Button>
    </form>
  );
};

// The rows sent and skipped, once the queue has sent them
const BatchProgress = ({ assessmentId, batchId }: { assessmentId: number; batchId: number }) => {
  const batch = useQuery(batchQueries.batch(assessmentId, batchId));
  const data = batch.data;
  if (batch.isError) return <Alert variant="error">{describeError(batch.error)}</Alert>;
  if (!data || data.status === 'queued') {
    return (
      <Alert variant="info">
        Sending {data?.total ?? ''} invitations. This page updates when they are ready.
      </Alert>
    );
  }
  if (data.status === 'failed') {
    return <Alert variant="error">The invitations were not sent: {data.error}</Alert>;
  }
  return (
    <div className="flex flex-col gap-3">
      <Alert variant={data.skipped > 0 ? 'warning' : 'success'}>
        {data.sent} invitations created, {data.skipped} skipped. Each person sees theirs in the app;
        copy a link below to share it another way.
      </Alert>
      <ul className="flex max-h-72 flex-col gap-2 overflow-y-auto text-[14px]">
        {data.rows.map((row) => (
          <li key={row.row} className="flex flex-wrap items-center gap-2">
            <span className="font-medium">{row.email}</span>
            {row.invite_url ? (
              <CopyLink url={row.invite_url} />
            ) : (
              <span className="text-slate-600">Skipped: {row.reason}</span>
            )}
          </li>
        ))}
      </ul>
    </div>
  );
};

const InviteMany = ({ assessmentId }: { readonly assessmentId: number }) => {
  const queue = useQueueInvitations(assessmentId);
  const [text, setText] = useState('');
  const [invalid, setInvalid] = useState<number[]>([]);
  const [batchId, setBatchId] = useState<number>();

  const send = () => {
    const parsed = parseInvitees(text);
    setInvalid(parsed.invalid);
    if (parsed.invalid.length > 0 || parsed.rows.length === 0) return;
    queue.mutate(
      {
        invitations: parsed.rows.map((row) => ({ email: row.email, full_name: row.fullName })),
        expires_in_days: BULK_EXPIRY_DAYS,
      },
      {
        onSuccess: (batch) => {
          setBatchId(batch.batch_id);
          setText('');
        },
      },
    );
  };

  return (
    <div className="flex flex-col gap-4">
      <Textarea
        label="People to invite"
        hint="One per line: email and name, separated by a comma. Paste a CSV with up to 500 people. Each link works for 7 days."
        rows={6}
        value={text}
        onChange={(event) => setText(event.target.value)}
        error={invalid.length > 0 ? `No valid email on line ${invalid.join(', ')}` : undefined}
      />
      {queue.error && <ErrorWithBilling error={queue.error} />}
      <Button className="w-fit" disabled={!text.trim()} isLoading={queue.isPending} onClick={send}>
        Create invitations
      </Button>
      {batchId !== undefined && <BatchProgress assessmentId={assessmentId} batchId={batchId} />}
    </div>
  );
};

// A new deadline for one invitation (its link stays the same)
const DeadlineDialog = ({
  invitation,
  open,
  onClose,
}: {
  invitation: Invitation;
  open: boolean;
  onClose: () => void;
}) => {
  const change = useChangeDeadline();
  const [value, setValue] = useState('');
  return (
    <Dialog open={open} onClose={onClose} title={`New deadline for ${invitation.full_name}`}>
      <form
        className="flex flex-col gap-4"
        onSubmit={(event) => {
          event.preventDefault();
          change.mutate(
            { invitationId: invitation.invitation_id, expiresAt: new Date(value).toISOString() },
            { onSuccess: onClose },
          );
        }}
      >
        <TextField
          label="Closes at"
          type="datetime-local"
          required
          value={value}
          onChange={(event) => setValue(event.target.value)}
          hint={`Now ${formatDate(invitation.expires_at, { withTime: true })}. They are told in the app.`}
        />
        {change.isError && <Alert variant="error">{describeError(change.error)}</Alert>}
        <Button type="submit" className="w-fit" disabled={!value} isLoading={change.isPending}>
          Save the deadline
        </Button>
      </form>
    </Dialog>
  );
};

const InvitationActions = ({
  invitation,
  assessmentId,
}: {
  readonly invitation: Invitation;
  readonly assessmentId: number;
}) => {
  const resend = useResendInvitation();
  const revoke = useRevokeAssessmentInvitation();
  const remind = useRemindInvitation();
  const [accommodationOpen, setAccommodationOpen] = useState(false);
  const [deadlineOpen, setDeadlineOpen] = useState(false);
  const error = resend.error ?? revoke.error ?? remind.error;
  const open = invitation.stage ? OPEN_STAGES.includes(invitation.stage) : false;
  return (
    <div className="flex flex-wrap items-center gap-1">
      {invitation.accommodation_status && (
        <>
          <Button variant="transparent" onClick={() => setAccommodationOpen(true)}>
            Accommodation
          </Button>
          <AccommodationDialog
            assessmentId={assessmentId}
            invitationId={invitation.invitation_id}
            candidate={invitation.full_name}
            open={accommodationOpen}
            onClose={() => setAccommodationOpen(false)}
          />
        </>
      )}
      {invitation.status === 'sent' && invitation.invite_url && (
        <CopyLink url={invitation.invite_url} />
      )}
      {open && invitation.stage !== 'in_progress' && (
        <Button
          variant="transparent"
          isLoading={remind.isPending}
          onClick={() => remind.mutate(invitation.invitation_id)}
        >
          Remind
        </Button>
      )}
      {open && (
        <>
          <Button variant="transparent" onClick={() => setDeadlineOpen(true)}>
            Deadline
          </Button>
          <DeadlineDialog
            invitation={invitation}
            open={deadlineOpen}
            onClose={() => setDeadlineOpen(false)}
          />
        </>
      )}
      {OPEN.includes(invitation.status) && (
        <Button
          variant="transparent"
          isLoading={resend.isPending}
          onClick={() => resend.mutate(invitation.invitation_id)}
        >
          New link
        </Button>
      )}
      {invitation.status === 'sent' && (
        <Button
          variant="transparent"
          isLoading={revoke.isPending}
          onClick={() => revoke.mutate(invitation.invitation_id)}
        >
          Cancel
        </Button>
      )}
      {error && <span className="text-[13px] text-red-700">{describeError(error)}</span>}
    </div>
  );
};

// How far the newest in-app notice got (CareerLine sends no email)
const noticeProgress = (notice: NoticeSummary) =>
  notice.opened_at
    ? `Link opened ${formatDate(notice.opened_at)}`
    : notice.seen_at
      ? `Notice seen ${formatDate(notice.seen_at)}`
      : notice.delivered_at
        ? `Notice delivered ${formatDate(notice.delivered_at)}`
        : 'Notice not delivered yet';

const ACCOMMODATION = {
  requested: 'Accommodation asked for',
  granted: 'Accommodation granted',
  declined: 'Accommodation declined',
} as const;

const columns = (canManage: boolean, assessmentId: number): TableColumn<Invitation>[] => [
  {
    key: 'person',
    header: 'Candidate',
    render: (row) => (
      <span className="flex flex-col">
        <span className="font-medium">{row.full_name}</span>
        <span className="text-[13px] text-slate-600">{row.email}</span>
      </span>
    ),
  },
  {
    key: 'status',
    header: 'Status',
    render: (row) => (
      <span className="flex flex-col items-start gap-1">
        {row.stage ? (
          <StatusLabel status={INVITATION_STAGE[row.stage].tone}>
            {INVITATION_STAGE[row.stage].label}
          </StatusLabel>
        ) : (
          <StatusLabel status={INVITATION_STATUS[row.status].tone}>
            {INVITATION_STATUS[row.status].label}
          </StatusLabel>
        )}
        {row.last_notice && (
          <span className="text-[13px] text-slate-600">{noticeProgress(row.last_notice)}</span>
        )}
        {row.accommodation_status && (
          <span className="text-[13px] text-slate-600">
            {ACCOMMODATION[row.accommodation_status]}
          </span>
        )}
      </span>
    ),
  },
  {
    key: 'opened',
    header: 'Opened',
    render: (row) => (row.opened_at ? formatDate(row.opened_at) : 'Not yet'),
  },
  { key: 'sent', header: 'Created', render: (row) => formatDate(row.sent_at) },
  { key: 'expires', header: 'Expires', render: (row) => formatDate(row.expires_at) },
  ...(canManage
    ? [
        {
          key: 'actions',
          header: 'Actions',
          render: (row: Invitation) => (
            <InvitationActions invitation={row} assessmentId={assessmentId} />
          ),
        },
      ]
    : []),
];

// Who has been invited to the published version, and the tools to invite more
export const InvitationsPanel = ({ assessment }: { readonly assessment: OrgAssessmentDetail }) => {
  const query = useQuery(assessmentQueries.invitations(assessment.assessment_id));
  const canManage = useOrganisationCan(ASSESSMENTS_MANAGE);
  const published = assessment.published_version_id !== null;

  return (
    <div className="flex flex-col gap-8">
      {!published && <Alert variant="info">Publish a version before inviting candidates.</Alert>}
      {canManage && published && !assessment.archived && (
        <>
          <Section title="Invite one person">
            <InviteOne assessmentId={assessment.assessment_id} />
          </Section>
          <Section title="Invite many people">
            <InviteMany assessmentId={assessment.assessment_id} />
          </Section>
        </>
      )}
      <QueryState query={query} loadingTitle="Loading invitations">
        {(page) => (
          <Table
            caption="Invitations"
            columns={columns(canManage, assessment.assessment_id)}
            rows={page.items}
            getRowKey={(row) => String(row.invitation_id)}
            empty={<p className="p-4 text-[15px] text-slate-600">No one has been invited yet.</p>}
          />
        )}
      </QueryState>
    </div>
  );
};
