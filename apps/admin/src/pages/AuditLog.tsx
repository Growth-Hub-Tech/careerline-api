import { useState } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { formatDate, type AuditEntry } from '@careerline/shared';
import { Button } from '@careerline/ui/Button';
import { QueryState } from '@careerline/ui/PageState';
import { Select } from '@careerline/ui/Select';
import { Table, type TableColumn } from '@careerline/ui/Table';
import { TextField } from '@careerline/ui/TextField';
import { AUDIT_PAGE_SIZE, adminQueries, type AuditLogFilters } from '../lib/api';

const ACTORS = [
  { value: '', label: 'Anyone' },
  { value: 'admin', label: 'Admins' },
  { value: 'account', label: 'Accounts' },
  { value: 'system', label: 'The system' },
] as const;

const COLUMNS: readonly TableColumn<AuditEntry>[] = [
  {
    key: 'when',
    header: 'When',
    render: (entry) => formatDate(entry.occurred_at, { withTime: true }),
  },
  {
    key: 'who',
    header: 'Who',
    render: (entry) =>
      entry.actor_id ? `${entry.actor_kind} ${entry.actor_id}` : entry.actor_kind,
  },
  {
    key: 'action',
    header: 'Action',
    render: (entry) => <code className="text-[13px]">{entry.action}</code>,
  },
  {
    key: 'target',
    header: 'Target',
    render: (entry) => (entry.target_type ? `${entry.target_type} ${entry.target_id ?? ''}` : '—'),
  },
  { key: 'organisation', header: 'Organisation', render: (entry) => entry.organisation_id ?? '—' },
  {
    key: 'details',
    header: 'Details',
    render: (entry) =>
      Object.keys(entry.details).length === 0 ? (
        '—'
      ) : (
        <code className="block max-w-[420px] text-[12px] break-words whitespace-pre-wrap">
          {JSON.stringify(entry.details)}
        </code>
      ),
  },
];

export const AuditLog = () => {
  const [filters, setFilters] = useState<AuditLogFilters>({ offset: 0 });
  const [action, setAction] = useState('');
  const page = useQuery({ ...adminQueries.auditLog(filters), placeholderData: keepPreviousData });

  const apply = (event: React.FormEvent) => {
    event.preventDefault();
    setFilters({ ...filters, offset: 0, action: action.trim() || undefined });
  };

  return (
    <div className="flex flex-col gap-8">
      <header className="flex flex-col gap-2">
        <h1 className="font-heading text-[28px] font-bold text-fg">Audit log</h1>
        <p className="max-w-[70ch] text-[15px] text-fg-muted">
          Who changed what, newest first. Entries can’t be changed or removed.
        </p>
      </header>
      <form
        onSubmit={apply}
        className="grid max-w-[720px] gap-4 sm:grid-cols-[1fr_200px_auto] sm:items-end"
      >
        <TextField
          label="Action"
          placeholder="For example feature_flag.changed"
          value={action}
          onChange={(event) => setAction(event.target.value)}
        />
        <Select
          label="By"
          options={ACTORS}
          value={filters.actorKind ?? ''}
          onChange={(event) =>
            setFilters({
              ...filters,
              offset: 0,
              actorKind: (event.target.value || undefined) as AuditLogFilters['actorKind'],
            })
          }
        />
        <Button type="submit" fullWidth={false} className="h-11">
          Filter
        </Button>
      </form>
      <QueryState query={page} loadingTitle="Loading the audit log">
        {({ items, total, offset }) => (
          <div className="flex flex-col gap-4">
            <Table
              caption="Audit log"
              columns={COLUMNS}
              rows={items}
              getRowKey={(entry) => String(entry.id)}
              empty="Nothing recorded yet."
            />
            {total > AUDIT_PAGE_SIZE && (
              <nav aria-label="Pages" className="flex items-center gap-3">
                <Button
                  variant="transparent"
                  border="solid"
                  fullWidth={false}
                  disabled={offset === 0}
                  onClick={() =>
                    setFilters({ ...filters, offset: Math.max(0, offset - AUDIT_PAGE_SIZE) })
                  }
                >
                  Newer
                </Button>
                <span className="text-[14px] text-fg-muted">
                  {offset + 1}–{Math.min(offset + AUDIT_PAGE_SIZE, total)} of {total}
                </span>
                <Button
                  variant="transparent"
                  border="solid"
                  fullWidth={false}
                  disabled={offset + AUDIT_PAGE_SIZE >= total}
                  onClick={() => setFilters({ ...filters, offset: offset + AUDIT_PAGE_SIZE })}
                >
                  Older
                </Button>
              </nav>
            )}
          </div>
        )}
      </QueryState>
    </div>
  );
};
