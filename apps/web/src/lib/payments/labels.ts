import type { Status } from '@careerline/ui/StatusLabel';
import type { CreditTransaction, Payment } from '../api';

export const PAYMENT_STATUS: Record<Payment['status'], { label: string; tone: Status }> = {
  pending: { label: 'Pending', tone: 'warning' },
  paid: { label: 'Paid', tone: 'success' },
  failed: { label: 'Failed', tone: 'error' },
  abandoned: { label: 'Not completed', tone: 'neutral' },
  refunded: { label: 'Refunded', tone: 'neutral' },
};

export const CREDIT_REASONS: Record<CreditTransaction['reason'], string> = {
  purchase: 'Bought credits',
  test_started: 'Started a test',
  refund: 'Refund',
  subscription_grant: 'Credits from your plan',
  invitation_sent: 'Sent an invitation',
  invitation_refund: 'Invitation revoked or expired',
  ai_used: 'AI work',
  ai_refund: 'AI work that did not finish',
  payment_refunded: 'Payment refunded',
  starter_grant: 'Starter credits',
};

// The invoice page of a paid payment: an organisation's when organisationId is given
export const invoicePath = (reference: string, organisationId?: number) =>
  `/billing/invoices/${encodeURIComponent(reference)}${
    organisationId === undefined ? '' : `?organisation=${organisationId}`
  }`;
