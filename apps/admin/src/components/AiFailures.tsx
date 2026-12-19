import { formatDate, type AIFailure } from '@careerline/shared';
import { Table, type TableColumn } from '@careerline/ui/Table';

const COLUMNS: readonly TableColumn<AIFailure>[] = [
  { key: 'when', header: 'When', render: (row) => formatDate(row.created_at, { withTime: true }) },
  { key: 'task', header: 'Task', render: (row) => row.task_key },
  { key: 'provider', header: 'Provider', render: (row) => row.provider ?? '—' },
  { key: 'model', header: 'Model', render: (row) => row.model ?? '—' },
  { key: 'error', header: 'Error', render: (row) => row.error_code ?? row.status },
  { key: 'org', header: 'Organisation', render: (row) => row.organisation_id ?? '—' },
];

export const AiFailures = ({ rows }: { rows: readonly AIFailure[] }) => (
  <Table
    caption="Failed AI requests"
    columns={COLUMNS}
    rows={rows}
    getRowKey={(row) => String(row.id)}
    empty="No failed AI requests."
  />
);
