import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { formatDate, type AdminMonitoring } from '@careerline/shared';
import { Button, LINK_CLASS } from '@careerline/ui/Button';
import { QueryState } from '@careerline/ui/PageState';
import { Section } from '@careerline/ui/Section';
import { Stat } from '@careerline/ui/Stat';
import { StatusLabel } from '@careerline/ui/StatusLabel';
import { Table, type TableColumn } from '@careerline/ui/Table';
import { AiFailures } from '../components/AiFailures';
import { adminQueries } from '../lib/api';

const when = (value: string | null) => (value ? formatDate(value, { withTime: true }) : 'Never');

const Health = ({ ok, good, bad }: { ok: boolean; good: string; bad: string }) => (
  <StatusLabel status={ok ? 'success' : 'error'}>{ok ? good : bad}</StatusLabel>
);

type DeadJob = AdminMonitoring['jobs']['recent_dead'][number];

const DEAD_JOBS: readonly TableColumn<DeadJob>[] = [
  { key: 'when', header: 'Gave up', render: (row) => when(row.finished_at) },
  { key: 'kind', header: 'Job', render: (row) => row.kind },
  { key: 'error', header: 'Last error', render: (row) => row.last_error ?? '—' },
];

const Summary = ({ data }: { data: AdminMonitoring }) => (
  <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
    <Stat
      label="Database"
      value={<Health ok={data.database.ok} good="Answering" bad="Not answering" />}
      hint={data.database.latency_ms === null ? undefined : `${data.database.latency_ms} ms`}
    />
    <Stat
      label="Background jobs"
      value={
        <Health ok={data.jobs.dead === 0} good="No dead jobs" bad={`${data.jobs.dead} dead`} />
      }
      hint={`${data.jobs.queued} queued, ${data.jobs.running} running${
        data.jobs.oldest_queued_at ? `, oldest since ${when(data.jobs.oldest_queued_at)}` : ''
      }`}
    />
    <Stat
      label="AI provider"
      value={
        <Health
          ok={data.ai.configured && data.ai.failures_24h === 0}
          good="Answering"
          bad={data.ai.configured ? `${data.ai.failures_24h} failures in 24 hours` : 'No key'}
        />
      }
      hint={`Last success ${when(data.ai.last_success_at)}`}
    />
    <Stat
      label="Payments"
      value={
        <Health
          ok={data.payments.configured && data.payments.failed_24h === 0}
          good="Working"
          bad={
            data.payments.configured ? `${data.payments.failed_24h} failed in 24 hours` : 'No key'
          }
        />
      }
      hint={`Last webhook ${when(data.payments.last_webhook_at)}; ${data.payments.pending_over_an_hour} pending over an hour`}
    />
  </div>
);

export const Monitoring = () => {
  const monitoring = useQuery(adminQueries.monitoring());

  return (
    <div className="flex flex-col gap-8">
      <header className="flex flex-wrap items-end justify-between gap-4">
        <div className="flex flex-col gap-2">
          <h1 className="font-heading text-[28px] font-bold text-fg">Monitoring</h1>
          <p className="max-w-[70ch] text-[15px] text-fg-muted">
            The database, background jobs, AI and payments as the API sees them now. Admin changes
            are in the{' '}
            <Link to="/audit-log" className={LINK_CLASS}>
              audit log
            </Link>
            .
          </p>
        </div>
        <Button
          variant="transparent"
          border="solid"
          fullWidth={false}
          disabled={monitoring.isFetching}
          onClick={() => void monitoring.refetch()}
        >
          Check again
        </Button>
      </header>
      <QueryState query={monitoring} loadingTitle="Checking">
        {(data) => (
          <>
            <p className="text-[14px] text-fg-muted">Checked {when(data.checked_at)}</p>
            <Summary data={data} />
            <Section title="Dead jobs" plain>
              <Table
                caption="Dead jobs"
                columns={DEAD_JOBS}
                rows={data.jobs.recent_dead}
                getRowKey={(row) => String(row.id)}
                empty="No dead jobs."
              />
            </Section>
            <Section title="Latest AI failures" plain>
              <AiFailures rows={data.recent_ai_failures} />
            </Section>
          </>
        )}
      </QueryState>
    </div>
  );
};
