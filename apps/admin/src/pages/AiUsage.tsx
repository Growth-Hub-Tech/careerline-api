import { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import {
  API_ROUTES,
  describeError,
  formatDate,
  type AIAlert,
  type AIBudget,
  type AIBudgetCreate,
} from '@careerline/shared';
import { aiBudgetSchema, type AiBudgetValues } from '@careerline/validation';
import { Alert } from '@careerline/ui/Alert';
import { Badge } from '@careerline/ui/Badge';
import { Button } from '@careerline/ui/Button';
import { Checkbox } from '@careerline/ui/Checkbox';
import { QueryState } from '@careerline/ui/PageState';
import { Section } from '@careerline/ui/Section';
import { Select } from '@careerline/ui/Select';
import { Stat } from '@careerline/ui/Stat';
import { Table, type TableColumn } from '@careerline/ui/Table';
import { TextField } from '@careerline/ui/TextField';
import { adminKeys, adminQueries, apiPatch, apiPost, type AIUsageGroup } from '../lib/api';
import { queryClient } from '../lib/queryClient';

const usd = (value: string | number | null | undefined) =>
  value === null || value === undefined
    ? '—'
    : new Intl.NumberFormat('en', {
        style: 'currency',
        currency: 'USD',
        maximumFractionDigits: 4,
      }).format(Number(value));

const refresh = () =>
  Promise.all([
    queryClient.invalidateQueries({ queryKey: adminKeys.ai }),
    queryClient.invalidateQueries({ queryKey: ['admin', 'audit-log'] }),
  ]);

const EMPTY: AiBudgetValues = {
  scope: 'platform',
  scopeRef: '',
  period: 'month',
  limitUsd: '',
  limitTokens: '',
  alertPercents: '80, 100',
  hardStop: true,
};

const scopeOf = (budget: AIBudget) => {
  if (budget.scope === 'platform') return 'The platform';
  if (budget.scope === 'organisation') return `Organisation ${budget.scope_ref}`;
  if (budget.scope === 'user') return `Learner ${budget.scope_ref}`;
  return `Task ${budget.scope_ref}`;
};

const BudgetForm = ({ onDone }: { onDone: () => void }) => {
  const [values, setValues] = useState(EMPTY);
  const [problem, setProblem] = useState<string>();
  const save = useMutation({
    mutationFn: (body: AIBudgetCreate) => apiPost<AIBudget>(API_ROUTES.admin.ai.budgets, body),
    onSuccess: () => refresh().then(onDone),
  });

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    const parsed = aiBudgetSchema.safeParse(values);
    if (!parsed.success) {
      setProblem(parsed.error.issues[0]?.message);
      return;
    }
    setProblem(undefined);
    const v = parsed.data;
    save.mutate({
      scope: v.scope,
      scope_ref: v.scope === 'platform' ? null : v.scopeRef,
      period: v.period,
      limit_usd: v.limitUsd || null,
      limit_tokens: v.limitTokens ? Number(v.limitTokens) : null,
      alert_percents: v.alertPercents
        ? v.alertPercents.split(',').map((p) => Number(p.trim()))
        : [],
      hard_stop: v.hardStop,
    });
  };

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      {problem && <Alert variant="error">{problem}</Alert>}
      {save.isError && <Alert variant="error">{describeError(save.error)}</Alert>}
      <div className="grid gap-4 sm:grid-cols-2">
        <Select
          label="For"
          value={values.scope}
          options={[
            { value: 'platform', label: 'The whole platform' },
            { value: 'organisation', label: 'One organisation' },
            { value: 'user', label: 'One learner' },
            { value: 'task', label: 'One AI task' },
          ]}
          onChange={(event) =>
            setValues({ ...values, scope: event.target.value as AiBudgetValues['scope'] })
          }
        />
        {values.scope !== 'platform' && (
          <TextField
            label={values.scope === 'task' ? 'Task key' : 'Id'}
            value={values.scopeRef}
            onChange={(event) => setValues({ ...values, scopeRef: event.target.value })}
          />
        )}
        <Select
          label="Period"
          value={values.period}
          options={[
            { value: 'month', label: 'A month' },
            { value: 'day', label: 'A day' },
          ]}
          onChange={(event) =>
            setValues({ ...values, period: event.target.value as AiBudgetValues['period'] })
          }
        />
        <TextField
          label="Limit in dollars"
          value={values.limitUsd}
          onChange={(event) => setValues({ ...values, limitUsd: event.target.value })}
        />
        <TextField
          label="Limit in tokens"
          value={values.limitTokens}
          onChange={(event) => setValues({ ...values, limitTokens: event.target.value })}
        />
        <TextField
          label="Alerts at (%)"
          value={values.alertPercents}
          hint="For example 50, 80, 100"
          onChange={(event) => setValues({ ...values, alertPercents: event.target.value })}
        />
      </div>
      <Checkbox
        label="Refuse AI requests past the limit (otherwise only alert)"
        checked={values.hardStop}
        onChange={(event) => setValues({ ...values, hardStop: event.target.checked })}
      />
      <div className="flex flex-wrap gap-3">
        <Button type="submit" fullWidth={false} isLoading={save.isPending}>
          Save budget
        </Button>
        <Button variant="transparent" border="solid" fullWidth={false} onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
};

const GROUPS: readonly { value: AIUsageGroup; label: string }[] = [
  { value: 'task', label: 'Task' },
  { value: 'feature', label: 'Feature' },
  { value: 'provider', label: 'Provider' },
  { value: 'model', label: 'Model' },
  { value: 'organisation', label: 'Organisation' },
  { value: 'learner', label: 'Learner' },
  { value: 'assessment', label: 'Assessment' },
  { value: 'day', label: 'Day' },
];

export const AiUsage = () => {
  const [groupBy, setGroupBy] = useState<AIUsageGroup>('task');
  const [days, setDays] = useState(30);
  const [adding, setAdding] = useState(false);
  const balance = useQuery(adminQueries.aiBalance());
  const budgets = useQuery(adminQueries.aiBudgets());
  const alerts = useQuery(adminQueries.aiAlerts());
  const usage = useQuery(adminQueries.aiUsage(groupBy, days));
  const toggle = useMutation({
    mutationFn: (budget: AIBudget) =>
      apiPatch<AIBudget>(API_ROUTES.admin.ai.budget(budget.id), { active: !budget.active }),
    onSettled: refresh,
  });

  const budgetColumns: readonly TableColumn<AIBudget>[] = [
    { key: 'scope', header: 'For', render: scopeOf },
    { key: 'period', header: 'Per', render: (b) => b.period },
    {
      key: 'limit',
      header: 'Limit',
      render: (b) =>
        [b.limit_usd ? usd(b.limit_usd) : null, b.limit_tokens ? `${b.limit_tokens} tokens` : null]
          .filter(Boolean)
          .join(' · '),
    },
    {
      key: 'spent',
      header: 'Used this period',
      render: (b) => `${usd(b.spent_usd)} · ${b.spent_tokens} tokens (${b.percent_used}%)`,
    },
    {
      key: 'state',
      header: 'State',
      render: (b) => {
        if (!b.active) return <Badge status="neutral">Paused</Badge>;
        if (b.percent_used >= 100)
          return <Badge status="error">{b.hard_stop ? 'Refusing' : 'Over'}</Badge>;
        return <Badge status="success">{b.hard_stop ? 'Hard limit' : 'Alerts only'}</Badge>;
      },
    },
    {
      key: 'toggle',
      header: '',
      align: 'right',
      render: (b) => (
        <Button
          variant="transparent"
          border="solid"
          fullWidth={false}
          className="h-9 text-[14px]"
          onClick={() => toggle.mutate(b)}
        >
          {b.active ? 'Pause' : 'Resume'}
        </Button>
      ),
    },
  ];

  const alertColumns: readonly TableColumn<AIAlert>[] = [
    { key: 'when', header: 'When', render: (a) => formatDate(a.created_at, { withTime: true }) },
    { key: 'budget', header: 'Budget', render: (a) => `#${a.budget_id}` },
    { key: 'percent', header: 'Passed', render: (a) => `${a.percent}%` },
    { key: 'spent', header: 'Used then', render: (a) => usd(a.spent_usd) },
  ];

  return (
    <div className="flex max-w-[1100px] flex-col gap-8">
      <header className="flex flex-col gap-2">
        <h1 className="font-heading text-[28px] font-bold text-fg">AI usage and budgets</h1>
        <p className="max-w-[70ch] text-[15px] text-fg-muted">
          Every AI request is recorded with its tokens and an estimated cost. Budgets stop or flag
          spending; alerts show here and in the audit log.
        </p>
      </header>
      <QueryState query={balance} loadingTitle="Loading the balance">
        {(data) => (
          <div className="flex flex-col gap-4">
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Stat label="Spent today (estimate)" value={usd(data.internal.spent_today_usd)} />
              <Stat label="This month (estimate)" value={usd(data.internal.spent_this_month_usd)} />
              <Stat
                label="Left of the monthly budget"
                value={usd(data.internal.remaining_this_month_usd)}
                hint={
                  data.internal.platform_monthly_limit_usd
                    ? `of ${usd(data.internal.platform_monthly_limit_usd)}`
                    : 'No platform budget'
                }
              />
              <Stat label="Projected month" value={usd(data.internal.projected_month_usd)} />
            </div>
            <p className="text-[14px] text-fg-muted">{data.internal.note}.</p>
            <Alert variant={data.provider_reported.available ? 'success' : 'info'}>
              {data.provider_reported.available
                ? `${data.provider ?? 'The provider'} reports ${usd(data.provider_reported.available_usd)} available (${data.provider_reported.source ?? 'its API'}).`
                : `${data.provider ?? 'Provider'} credit: ${data.provider_reported.reason ?? 'not reported'}`}
            </Alert>
          </div>
        )}
      </QueryState>
      <Section title="Budgets">
        {toggle.isError && <Alert variant="error">{describeError(toggle.error)}</Alert>}
        {adding ? (
          <BudgetForm onDone={() => setAdding(false)} />
        ) : (
          <Button fullWidth={false} className="self-start" onClick={() => setAdding(true)}>
            New budget
          </Button>
        )}
        <QueryState query={budgets} loadingTitle="Loading the budgets">
          {(list) => (
            <Table
              caption="AI budgets"
              columns={budgetColumns}
              rows={list}
              getRowKey={(b) => String(b.id)}
              empty="No budgets: AI spending has no limit."
            />
          )}
        </QueryState>
      </Section>
      <Section title="Usage">
        <div className="grid gap-4 sm:grid-cols-2">
          <Select
            label="Group by"
            value={groupBy}
            options={GROUPS}
            onChange={(event) => setGroupBy(event.target.value as AIUsageGroup)}
          />
          <Select
            label="Period"
            value={String(days)}
            options={[
              { value: '1', label: 'Last 24 hours' },
              { value: '7', label: 'Last 7 days' },
              { value: '30', label: 'Last 30 days' },
              { value: '90', label: 'Last 90 days' },
            ]}
            onChange={(event) => setDays(Number(event.target.value))}
          />
        </div>
        <QueryState query={usage} loadingTitle="Loading the usage">
          {(report) => (
            <Table
              caption="AI usage"
              columns={[
                {
                  key: 'key',
                  header: GROUPS.find((g) => g.value === groupBy)?.label ?? 'Group',
                  render: (r) =>
                    groupBy === 'day' && r.key ? formatDate(String(r.key)) : String(r.key ?? '—'),
                },
                { key: 'calls', header: 'Requests', align: 'right', render: (r) => r.calls },
                { key: 'failed', header: 'Not answered', align: 'right', render: (r) => r.failed },
                {
                  key: 'tokens',
                  header: 'Tokens',
                  align: 'right',
                  render: (r) => r.total_tokens,
                },
                {
                  key: 'cost',
                  header: 'Cost (estimate)',
                  align: 'right',
                  render: (r) =>
                    `${usd(r.cost_usd)}${r.unpriced ? ` +${r.unpriced} unpriced` : ''}`,
                },
              ]}
              rows={report.rows}
              getRowKey={(r) => String(r.key)}
              empty="No AI requests in this period."
            />
          )}
        </QueryState>
      </Section>
      <Section title="Alerts">
        <QueryState query={alerts} loadingTitle="Loading the alerts">
          {(list) => (
            <Table
              caption="Budget alerts"
              columns={alertColumns}
              rows={list}
              getRowKey={(a) => String(a.id)}
              empty="No alerts."
            />
          )}
        </QueryState>
      </Section>
    </div>
  );
};
