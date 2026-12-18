import { useState, type FormEvent } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { formatDate, formatMoney, type AdminDashboard } from '@careerline/shared';
import { Button } from '@careerline/ui/Button';
import { LineChart } from '@careerline/ui/LineChart';
import { QueryState } from '@careerline/ui/PageState';
import { Stat } from '@careerline/ui/Stat';
import { TextField } from '@careerline/ui/TextField';
import { adminQueries, type DateRange } from '../lib/api';

const NAIRA = 'NGN';
const number = (value: number) => value.toLocaleString('en-GB');
const usd = (value: number | string) => `$${Number(value).toFixed(2)}`;
const naira = (kobo: number) => formatMoney({ amount: kobo, currency: NAIRA });

const points = (series: AdminDashboard['series']['signups']) =>
  series.map((point) => ({ label: formatDate(point.day), value: point.value }));

const Totals = ({ totals }: { totals: AdminDashboard['totals'] }) => (
  <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
    <Stat label="Individual accounts" value={number(totals.individuals)} hint="Now" />
    <Stat
      label="Organisations"
      value={number(totals.organisations)}
      hint={`${number(totals.organisation_members)} members now`}
    />
    <Stat label="Sign-ups" value={number(totals.signups)} hint="In the period" />
    <Stat
      label="Assessments created"
      value={number(totals.assessments_created)}
      hint="By organisations, in the period"
    />
    <Stat
      label="Attempts finished"
      value={number(totals.attempts_completed)}
      hint={`${number(totals.attempts_started)} started`}
    />
    <Stat
      label="Revenue"
      value={formatMoney(totals.revenue)}
      hint={`${number(totals.payments_succeeded)} paid, ${number(totals.payments_failed)} failed`}
    />
    <Stat
      label="Live plans"
      value={number(totals.active_subscriptions)}
      hint="Individual and organisation"
    />
    <Stat
      label="AI cost (estimated)"
      value={usd(totals.ai_cost_usd)}
      hint={`${number(totals.ai_requests)} requests, ${number(totals.ai_failed_requests)} failed, ${number(totals.ai_tokens)} tokens`}
    />
    <Stat
      label="AI budget left this month"
      value={
        totals.ai_remaining_this_month_usd === null
          ? 'No budget set'
          : usd(totals.ai_remaining_this_month_usd)
      }
    />
  </div>
);

export const Dashboard = () => {
  const [range, setRange] = useState<DateRange>({});
  const [since, setSince] = useState('');
  const [until, setUntil] = useState('');
  const dashboard = useQuery({
    ...adminQueries.dashboard(range),
    placeholderData: keepPreviousData,
  });

  const apply = (event: FormEvent) => {
    event.preventDefault();
    setRange({ since: since || undefined, until: until || undefined });
  };

  return (
    <div className="flex flex-col gap-8">
      <header className="flex flex-col gap-2">
        <h1 className="font-heading text-[28px] font-bold text-fg">Dashboard</h1>
        <p className="max-w-[70ch] text-[15px] text-fg-muted">
          The platform at a glance. Figures marked “now” ignore the dates; the rest count the period
          (the last 30 days unless you pick dates).
        </p>
      </header>
      <form
        onSubmit={apply}
        className="grid max-w-[640px] gap-4 sm:grid-cols-[1fr_1fr_auto] sm:items-end"
      >
        <TextField
          label="From"
          type="date"
          value={since}
          onChange={(e) => setSince(e.target.value)}
        />
        <TextField
          label="To"
          type="date"
          value={until}
          onChange={(e) => setUntil(e.target.value)}
        />
        <Button type="submit" fullWidth={false} className="h-11">
          Show
        </Button>
      </form>
      <QueryState query={dashboard} loadingTitle="Loading the dashboard">
        {(data) => (
          <>
            <p className="text-[14px] text-fg-muted">
              {formatDate(data.since)} to {formatDate(data.until)}
            </p>
            <Totals totals={data.totals} />
            <div className="grid gap-6 lg:grid-cols-2">
              <LineChart
                title="Sign-ups per day"
                data={points(data.series.signups)}
                format={number}
                valueHeading="Sign-ups"
              />
              <LineChart
                title="Attempts finished per day"
                data={points(data.series.attempts_completed)}
                format={number}
                valueHeading="Attempts"
              />
              <LineChart
                title="Revenue per day"
                data={points(data.series.revenue)}
                format={naira}
                valueHeading="Revenue"
              />
              <LineChart
                title="Estimated AI cost per day"
                data={points(data.series.ai_cost_usd)}
                format={usd}
                valueHeading="Cost"
              />
            </div>
          </>
        )}
      </QueryState>
    </div>
  );
};
