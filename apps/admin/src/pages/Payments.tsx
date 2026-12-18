import { useState, type FormEvent } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import {
  API_ROUTES,
  describeError,
  formatDate,
  formatMoney,
  type AdminPayment,
  type RefundStarted,
} from '@careerline/shared';
import { Alert } from '@careerline/ui/Alert';
import { Button, LINK_CLASS } from '@careerline/ui/Button';
import { Dialog } from '@careerline/ui/Dialog';
import { QueryState } from '@careerline/ui/PageState';
import { Select } from '@careerline/ui/Select';
import { Table, type TableColumn } from '@careerline/ui/Table';
import { TextField } from '@careerline/ui/TextField';
import { Pager } from '../components/Pager';
import { SearchForm } from '../components/SearchForm';
import { useAccountAction } from '../lib/accountActions';
import { LIST_PAGE_SIZE, adminQueries, apiPost, type ListFilters } from '../lib/api';

const STATUSES: Record<AdminPayment['status'], string> = {
  pending: 'Pending',
  paid: 'Paid',
  failed: 'Failed',
  abandoned: 'Not completed',
  refunded: 'Refunded',
};

const REFUND_STATES: Record<NonNullable<AdminPayment['refund_status']>, string> = {
  pending: 'Refund pending',
  processed: 'Refunded',
  failed: 'Refund failed',
};

const STATUS_OPTIONS = [
  { value: '', label: 'Any status' },
  ...Object.entries(STATUSES).map(([value, label]) => ({ value, label })),
];
const MIN_REASON = 3;

// The API refunds a paid payment once: a payment with any refund, even a failed one, has had its turn
const canRefund = (payment: AdminPayment) =>
  payment.status === 'paid' && payment.refund_status === null;

const RefundDialog = ({ payment, onClose }: { payment: AdminPayment; onClose: () => void }) => {
  const [reason, setReason] = useState('');
  const [started, setStarted] = useState<RefundStarted | null>(null);
  const refund = useAccountAction(
    () =>
      apiPost<RefundStarted>(API_ROUTES.admin.refund(payment.reference), { reason: reason.trim() }),
    setStarted,
  );
  const submit = (event: FormEvent) => {
    event.preventDefault();
    refund.mutate(undefined);
  };
  return (
    <Dialog
      open
      onClose={onClose}
      title={`Refund ${formatMoney(payment.amount)}?`}
      description={`To ${payment.learner_email}, for ${payment.description}. The money goes back through Paystack; when Paystack confirms, the credits this payment bought are removed, as far as the balance allows.`}
    >
      {started ? (
        <div className="flex flex-col gap-4">
          <Alert variant="success">
            Refund requested. It shows as {REFUND_STATES[started.status].toLowerCase()} until
            Paystack confirms it.
          </Alert>
          <Button fullWidth={false} onClick={onClose}>
            Close
          </Button>
        </div>
      ) : (
        <form onSubmit={submit} className="flex flex-col gap-4">
          <TextField
            label="Reason"
            hint="Kept in the audit log"
            value={reason}
            onChange={(event) => setReason(event.target.value)}
            maxLength={300}
            required
          />
          {refund.error ? <Alert variant="error">{describeError(refund.error)}</Alert> : null}
          <div className="flex flex-wrap justify-end gap-3">
            <Button variant="transparent" border="solid" fullWidth={false} onClick={onClose}>
              Cancel
            </Button>
            <Button
              type="submit"
              fullWidth={false}
              disabled={reason.trim().length < MIN_REASON || refund.isPending}
            >
              Refund
            </Button>
          </div>
        </form>
      )}
    </Dialog>
  );
};

export const Payments = () => {
  const [filters, setFilters] = useState<ListFilters>({ offset: 0 });
  const [refunding, setRefunding] = useState<AdminPayment | null>(null);
  const page = useQuery({ ...adminQueries.payments(filters), placeholderData: keepPreviousData });

  const columns: readonly TableColumn<AdminPayment>[] = [
    { key: 'date', header: 'Date', render: (row) => formatDate(row.created_at) },
    {
      key: 'who',
      header: 'Account',
      render: (row) => (
        <Link to={`/users/${row.learner_id}`} className={LINK_CLASS}>
          {row.learner_email}
        </Link>
      ),
    },
    { key: 'what', header: 'What', render: (row) => row.description },
    { key: 'amount', header: 'Amount', align: 'right', render: (row) => formatMoney(row.amount) },
    {
      key: 'status',
      header: 'Status',
      render: (row) =>
        row.refund_status ? REFUND_STATES[row.refund_status] : STATUSES[row.status],
    },
    { key: 'reference', header: 'Reference', render: (row) => <code>{row.reference}</code> },
    {
      key: 'refund',
      header: 'Refund',
      render: (row) =>
        canRefund(row) ? (
          <Button
            variant="transparent"
            border="solid"
            fullWidth={false}
            onClick={() => setRefunding(row)}
          >
            Refund
          </Button>
        ) : null,
    },
  ];

  return (
    <div className="flex flex-col gap-8">
      <header className="flex flex-col gap-2">
        <h1 className="font-heading text-[28px] font-bold text-fg">Payments</h1>
        <p className="max-w-[70ch] text-[15px] text-fg-muted">
          Every payment, newest first. A paid payment can be refunded once.
        </p>
      </header>
      <div className="flex flex-wrap items-end gap-6">
        <SearchForm
          label="Reference or email"
          placeholder="For example CL-"
          onSearch={(q) => setFilters({ ...filters, offset: 0, q })}
        />
        <div className="w-[220px]">
          <Select
            label="Status"
            options={STATUS_OPTIONS}
            value={filters.status ?? ''}
            onChange={(event) =>
              setFilters({ ...filters, offset: 0, status: event.target.value || undefined })
            }
          />
        </div>
      </div>
      <QueryState query={page} loadingTitle="Loading payments">
        {({ items, total, offset }) => (
          <div className="flex flex-col gap-4">
            <Table
              caption="Payments"
              columns={columns}
              rows={items}
              getRowKey={(row) => row.reference}
              empty="No payment matches."
            />
            <Pager
              offset={offset}
              total={total}
              pageSize={LIST_PAGE_SIZE}
              onChange={(next) => setFilters({ ...filters, offset: next })}
            />
          </div>
        )}
      </QueryState>
      {refunding && <RefundDialog payment={refunding} onClose={() => setRefunding(null)} />}
    </div>
  );
};
