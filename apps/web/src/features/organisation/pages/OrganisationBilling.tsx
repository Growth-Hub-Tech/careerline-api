import { useState } from 'react';
import { useQueries } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Button, LINK_CLASS } from '@careerline/ui/Button';
import { QueryState } from '@careerline/ui/PageState';
import { Section } from '@careerline/ui/Section';
import { Stat } from '@careerline/ui/Stat';
import { StatusLabel } from '@careerline/ui/StatusLabel';
import { Table, type TableColumn } from '@careerline/ui/Table';
import { formatDate, formatMoney } from '@careerline/shared';
import type { Catalogue, CreditPack, CreditTransaction, Payment, Plan } from '../../../lib/api';
import { combineResults, paymentQueries } from '../../../lib/api/queries';
import { CREDIT_REASONS, invoicePath, PAYMENT_STATUS } from '../../../lib/payments/labels';
import { BuyDialog, type BuyItem } from '../../../components/BuyDialog';
import { organisationQueries } from '../api/organisation';
import { useOrganisationCan } from '../lib/permissions';

const RETURN_TO = '/organisation/billing';
const KIND_LABEL: Record<CreditPack['kind'], string> = {
  assessment: 'assessment credits',
  ai: 'AI credits',
};
const PER: Record<Plan['interval'], string> = { monthly: 'a month', yearly: 'a year' };

const packItem = (pack: CreditPack): BuyItem => ({
  kind: 'credit_pack',
  id: pack.pack_id,
  name: pack.name,
  price: pack.price,
  summary: `${pack.credits} ${KIND_LABEL[pack.kind]}`,
});

const planItem = (plan: Plan): BuyItem => ({
  kind: 'subscription_plan',
  id: plan.plan_id,
  name: plan.name,
  price: plan.price,
  summary: `${plan.credits_per_interval} assessment and ${plan.ai_credits_per_interval} AI credits ${PER[plan.interval]}`,
  seats: plan.seats,
});

const ledgerColumns: readonly TableColumn<CreditTransaction>[] = [
  { key: 'date', header: 'Date', render: (row) => formatDate(row.created_at) },
  { key: 'reason', header: 'What happened', render: (row) => CREDIT_REASONS[row.reason] },
  { key: 'kind', header: 'Credits', render: (row) => KIND_LABEL[row.kind] },
  {
    key: 'change',
    header: 'Change',
    align: 'right',
    render: (row) => (row.change > 0 ? `+${row.change}` : `−${Math.abs(row.change)}`),
  },
  { key: 'balance', header: 'Balance', align: 'right', render: (row) => row.balance_after },
];

const paymentColumns = (organisationId: number): readonly TableColumn<Payment>[] => [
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
        <Link to={invoicePath(row.reference, organisationId)} className={LINK_CLASS}>
          {row.invoice_number}
        </Link>
      ) : null,
  },
];

const BuySection = ({
  catalogue,
  onBuy,
}: {
  catalogue: Catalogue;
  onBuy: (item: BuyItem) => void;
}) => {
  const plans = catalogue.plans.filter((plan) => plan.audience === 'organisation');
  const offers: { key: string; item: BuyItem }[] = [
    ...catalogue.credit_packs.map((pack) => ({
      key: `pack-${pack.pack_id}`,
      item: packItem(pack),
    })),
    ...plans.map((plan) => ({ key: `plan-${plan.plan_id}`, item: planItem(plan) })),
  ];
  if (offers.length === 0) return <p className="text-[15px] text-slate-600">Nothing is on sale.</p>;
  return (
    <ul className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
      {offers.map(({ key, item }) => (
        <li
          key={key}
          className="flex flex-col gap-2 rounded-xl border border-slate-200 p-4 dark:border-line"
        >
          <p className="font-semibold text-slate-900 dark:text-fg">{item.name}</p>
          <p className="text-[20px] font-bold text-slate-950 dark:text-fg">
            {formatMoney(item.price)}
          </p>
          <p className="text-[14px] text-slate-600">{item.summary}</p>
          <Button fullWidth={false} onClick={() => onBuy(item)}>
            Buy
          </Button>
        </li>
      ))}
    </ul>
  );
};

// The organisation's wallet: its credits, what things cost, buying more, and where they went
export const OrganisationBilling = () => {
  const canBuy = useOrganisationCan('organisation.billing.manage');
  const [buying, setBuying] = useState<BuyItem | null>(null);
  const page = useQueries({
    queries: [organisationQueries.billing(), paymentQueries.catalogue()],
    combine: combineResults,
  });

  return (
    <div className="flex w-full max-w-[1100px] flex-col gap-8 px-5 py-10 sm:px-20">
      <header className="flex flex-col gap-2">
        <h1 className="page-title">Organisation billing</h1>
        <p className="max-w-[60ch] text-[15px] text-slate-600">
          Invitations to your assessments use assessment credits, and AI reports and generation use
          AI credits. Credits do not expire.
        </p>
      </header>
      <QueryState query={page} loadingTitle="Loading your organisation's billing">
        {([billing, catalogue]) => (
          <>
            <div className="grid gap-4 sm:grid-cols-3">
              <Stat label="Assessment credits" value={String(billing.credits.assessment)} />
              <Stat label="AI credits" value={String(billing.credits.ai)} />
              <Stat
                label="Plan"
                value={billing.plan ? billing.plan.plan_name : 'No plan'}
                hint={
                  billing.plan
                    ? `Until ${formatDate(billing.plan.current_period_end)}`
                    : 'Team audits and the heatmap come with a plan'
                }
              />
            </div>
            {catalogue.usage_prices.length > 0 && (
              <Section title="What things cost">
                <ul className="flex flex-col gap-1 text-[15px] text-slate-700">
                  {catalogue.usage_prices.map((price) => (
                    <li key={price.usage_key}>
                      {price.description}: {price.credits} {KIND_LABEL[price.kind]}
                    </li>
                  ))}
                </ul>
              </Section>
            )}
            {canBuy && (
              <Section title="Buy credits or a plan">
                <BuySection catalogue={catalogue} onBuy={setBuying} />
              </Section>
            )}
            <Section title="Credit history" plain>
              {billing.transactions.length === 0 ? (
                <p className="text-[15px] text-slate-600">No credit changes yet.</p>
              ) : (
                <Table
                  caption="Credit history"
                  columns={ledgerColumns}
                  rows={billing.transactions}
                  getRowKey={(row) => String(row.transaction_id)}
                />
              )}
            </Section>
            <Section title="Payments" plain>
              {billing.payments.items.length === 0 ? (
                <p className="text-[15px] text-slate-600">No payments yet.</p>
              ) : (
                <Table
                  caption="Payments"
                  columns={paymentColumns(billing.organisation_id)}
                  rows={billing.payments.items}
                  getRowKey={(row) => row.reference}
                />
              )}
            </Section>
            <BuyDialog
              item={buying}
              returnTo={RETURN_TO}
              organisationId={billing.organisation_id}
              onClose={() => setBuying(null)}
            />
          </>
        )}
      </QueryState>
    </div>
  );
};
