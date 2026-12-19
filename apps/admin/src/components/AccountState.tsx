import { StatusLabel, type Status } from '@careerline/ui/StatusLabel';
import type { AdminUser } from '@careerline/shared';

const STATES: Record<AdminUser['state'], { label: string; tone: Status }> = {
  active: { label: 'Active', tone: 'success' },
  suspended: { label: 'Suspended', tone: 'warning' },
  deleted: { label: 'Deleted', tone: 'neutral' },
};

// A person's or an organisation's state, in words as well as colour
export const AccountState = ({ state }: { state: AdminUser['state'] }) => (
  <StatusLabel status={STATES[state].tone}>{STATES[state].label}</StatusLabel>
);
