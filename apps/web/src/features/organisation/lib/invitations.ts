import type { Invitation, InvitationStage } from '../../../lib/api';
import type { Status } from '@careerline/ui/StatusLabel';

export const SHORTLIST_LIMIT = 25;

export const INVITATION_STATUS: Record<
  Invitation['status'],
  { readonly label: string; readonly tone: Status }
> = {
  sent: { label: 'Sent', tone: 'info' },
  accepted: { label: 'In progress', tone: 'warning' },
  completed: { label: 'Completed', tone: 'success' },
  expired: { label: 'Expired', tone: 'neutral' },
  revoked: { label: 'Cancelled', tone: 'neutral' },
};

// Where an assessment invitation is: submitted is handed in but not scored yet
export const INVITATION_STAGE: Record<
  InvitationStage,
  { readonly label: string; readonly tone: Status }
> = {
  invited: { label: 'Invited', tone: 'info' },
  accepted: { label: 'Accepted', tone: 'info' },
  in_progress: { label: 'In progress', tone: 'warning' },
  submitted: { label: 'Submitted, being marked', tone: 'warning' },
  completed: { label: 'Completed', tone: 'success' },
  expired: { label: 'Expired', tone: 'neutral' },
  revoked: { label: 'Cancelled', tone: 'neutral' },
  disqualified: { label: 'Disqualified', tone: 'error' },
};

/** Stages that can still change (a new deadline, a reminder). */
export const OPEN_STAGES: readonly InvitationStage[] = ['invited', 'accepted', 'in_progress'];
