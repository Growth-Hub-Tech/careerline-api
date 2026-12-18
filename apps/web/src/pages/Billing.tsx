import { useId, useState } from 'react';
import { useQueries } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Alert } from '@careerline/ui/Alert';
import { Button, PRIMARY_ACTION, LINK_CLASS } from '@careerline/ui/Button';
import { Dialog } from '@careerline/ui/Dialog';
import { QueryState } from '@careerline/ui/PageState';
import { StatusLabel, type Status } from '@careerline/ui/StatusLabel';
import { Table, type TableColumn } from '@careerline/ui/Table';
import type { Payment, Subscription } from '../lib/api';
import { describeError } from '@careerline/shared';
import {
  combineResults,
  paymentQueries,
  useCancelSubscription,
  useResumeSubscription,
} from '../lib/api/queries';
import { formatDate, formatMoney } from '@careerline/shared';
import { invoicePath, PAYMENT_STATUS } from '../lib/payments/labels';

const PRICING = `/pricing?return=${encodeURIComponent('/billing')}`;

const PLAN_STATUS: Record<Subscription['status'], { label: string; tone: Status }> = {
  active: { label: 'Active', tone: 'success' },
  past_due: { label: 'Payment failed', tone: 'error' },
  cancelled: { label: 'Ended', tone: 'neutral' },
};

const PAYMENTS: readonly TableColumn<Payment>[] = [
  { key: 'date', header: 'Date', render: (row) => formatDate(row.created_at) },
  { key: 'item', header: 'What', render: (row) => row.description },
  { key: 'amount', header: 'Amount', align: 'right', render: (row) => formatMoney(row.amount) },
  {
    key: 'status',
    header: 'Status',
    render: (row) => (
      <StatusLabel status={PAYMENT_STATUS[row.status].tone}>
        {PAYMENT_STATUS[row.status].label}
      </StatusLabel>
    ),
  },
  {
    key: 'invoice',
    header: 'Invoice',
    render: (row) =>
      row.invoice_number ? (
        <Link to={invoicePath(row.reference)} className={LINK_CLASS}>
          {row.invoice_number}
        </Link>
      ) : null,
  },
];

const planDate = (plan: Subscription) => {
  if (plan.status === 'past_due') return null;
  if (plan.status === 'cancelled') return `Ended on ${formatDate(plan.current_period_end)}`;
  if (plan.cancel_at_period_end) return `Cancels on ${formatDate(plan.current_period_end)}`;
  return `Renews on ${formatDate(plan.current_period_end)}`;
};

const PlanSection = ({ plan }: { plan: Subscription | null }) => {
  const headingId = useId();
  const cancelPlan = useCancelSubscription();
  const resumePlan = useResumeSubscription();
  const [isAsking, setIsAsking] = useState(false);
  const error = cancelPlan.error ?? resumePlan.error;

  const cancel = () => {
    resumePlan.reset();
    cancelPlan.mutate(undefined, { onSuccess: () => setIsAsking(false) });
  };

  const resume = () => {
    cancelPlan.reset();
    resumePlan.mutate();
  };

  const canCancel = plan?.status === 'active' && !plan.cancel_at_period_end;
  // Set to cancel but not ended yet: undo the cancellation (the API refuses a new subscription
  // while a plan is still running)
  const canResume = plan?.cancel_at_period_end === true && plan.status !== 'cancelled';
  const offerAgain = plan && plan.status !== 'active';

  return (
    <section
      aria-labelledby={headingId}
      className="flex flex-col gap-4 rounded-2xl border border-slate-200 bg-white p-6"
    >
      <h2 id={headingId} className="text-[20px] font-bold text-slate-800">
        Your plan
      </h2>
      {plan?.status === 'past_due' && (
        <Alert variant="error">
          Your last payment failed. Pay by {formatDate(plan.current_period_end)} to keep your plan.
        </Alert>
      )}
      {plan ? (
        <div className="flex flex-col gap-2">
          <p className="flex flex-wrap items-center gap-3 text-[18px] font-semibold text-slate-900">
            {plan.plan_name}
            <StatusLabel status={PLAN_STATUS[plan.status].tone}>
              {PLAN_STATUS[plan.status].label}
            </StatusLabel>
          </p>
          {planDate(plan) && <p className="text-[15px] text-slate-600">{planDate(plan)}</p>}
          {plan.seats !== null && (
            <p className="text-[15px] text-slate-600">Up to {plan.seats} seats</p>
          )}
        </div>
      ) : (
        <p className="text-[15px] text-slate-600">You have no plan.</p>
      )}
      {error && !isAsking && <Alert variant="error">{describeError(error)}</Alert>}
      <div className="flex flex-wrap gap-3">
        {canResume && (
          <Button fullWidth={false} isLoading={resumePlan.isPending} onClick={resume}>
            Keep my plan
          </Button>
        )}
        {canCancel && (
          <Button
            variant="transparent"
            border="solid"
            fullWidth={false}
            onClick={() => setIsAsking(true)}
          >
            Cancel plan
          </Button>
        )}
        {offerAgain && (
          <Link to={PRICING} className={`${PRIMARY_ACTION} w-fit`}>
            Subscribe again
          </Link>
        )}
        {!plan && (
          <Link to={PRICING} className={`${PRIMARY_ACTION} w-fit`}>
            Compare plans and one-off prices
          </Link>
        )}
      </div>
      {plan && (
        <Dialog
          open={isAsking}
          onClose={() => setIsAsking(false)}
          title="Cancel your plan?"
          description={`You keep it until ${formatDate(plan.current_period_end)}. After that it will not renew.`}
          footer={
            <>
              <Button
                variant="transparent"
                border="solid"
                fullWidth={false}
                onClick={() => setIsAsking(false)}
              >
                Keep my plan
              </Button>
              <Button fullWidth={false} isLoading={cancelPlan.isPending} onClick={cancel}>
                Cancel plan
              </Button>
            </>
          }
        >
          {cancelPlan.isError && <Alert variant="error">{describeError(cancelPlan.error)}</Alert>}
        </Dialog>
      )}
    </section>
  );
};

export const Billing = () => {
  const billing = useQueries({
    queries: [paymentQueries.subscription(), paymentQueries.list()],
    combine: combineResults,
  });

  return (
    <div className="flex w-full max-w-[1100px] flex-col gap-8 px-5 py-10 sm:px-20">
      <header className="flex flex-col gap-2">
        <h1 className="page-title">Billing</h1>
        <p className="max-w-[60ch] text-[15px] text-slate-600">
          Your plan, when it renews, and what you have paid.
        </p>
      </header>
      <QueryState query={billing} loadingTitle="Loading your billing">
        {([plan, payments]) => (
          <>
            <PlanSection plan={plan} />
            <section className="flex flex-col gap-3">
              <h2 className="text-[20px] font-bold text-slate-800">Payments</h2>
              {payments.length === 0 ? (
                <p className="text-[15px] text-slate-600">No payments yet.</p>
              ) : (
                <Table
                  caption="Payments"
                  columns={PAYMENTS}
                  rows={payments}
                  getRowKey={(row) => `${row.reference}-${row.created_at}-${row.status}`}
                />
              )}
              <Link to="/credits" className={`${LINK_CLASS} w-fit`}>
                See your credits
              </Link>
            </section>
          </>
        )}
      </QueryState>
    </div>
  );
};
