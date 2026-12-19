import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { PRIMARY_ACTION, LINK_CLASS } from '@careerline/ui/Button';
import { Checkbox } from '@careerline/ui/Checkbox';
import { EmptyState } from '@careerline/ui/EmptyState';
import { QueryState } from '@careerline/ui/PageState';
import { StatusLabel } from '@careerline/ui/StatusLabel';
import { Table, type TableColumn } from '@careerline/ui/Table';
import { formatDate } from '@careerline/shared';
import type { OrgAssessmentSummary } from '@careerline/shared';
import { assessmentQueries } from '../api/assessments';
import { ASSESSMENTS_MANAGE, VERSION_STATUS } from '../lib/assessments';
import { useOrganisationCan } from '../lib/permissions';

const COLUMNS: readonly TableColumn<OrgAssessmentSummary>[] = [
  {
    key: 'name',
    header: 'Assessment',
    render: (row) => (
      <Link to={`/assessments/${row.assessment_id}`} className={LINK_CLASS}>
        {row.name}
      </Link>
    ),
  },
  {
    key: 'version',
    header: 'Latest version',
    render: ({ latest_version: version }) => (
      <span className="flex items-center gap-2">
        v{version.version_no}
        <StatusLabel status={VERSION_STATUS[version.status].tone}>
          {VERSION_STATUS[version.status].label}
        </StatusLabel>
      </span>
    ),
  },
  { key: 'invited', header: 'Invited', align: 'right' },
  { key: 'completed', header: 'Completed', align: 'right' },
  { key: 'created', header: 'Created', render: (row) => formatDate(row.created_at) },
];

// The organisation's own assessments, newest first
export const Assessments = () => {
  const [archived, setArchived] = useState(false);
  const query = useQuery(assessmentQueries.list(archived));
  const canManage = useOrganisationCan(ASSESSMENTS_MANAGE);

  return (
    <div className="flex w-full max-w-[1000px] flex-col gap-8 px-5 py-10 sm:px-20">
      <div className="flex flex-wrap items-center justify-between gap-4">
        <h1 className="page-title">Assessments</h1>
        <div className="flex flex-wrap items-center gap-4">
          <Link to="/assessments/candidates" className={LINK_CLASS}>
            All candidates
          </Link>
          {canManage && (
            <Link to="/assessments/new" className={PRIMARY_ACTION}>
              New assessment
            </Link>
          )}
        </div>
      </div>
      <Checkbox
        label="Show archived assessments"
        checked={archived}
        onChange={(event) => setArchived(event.target.checked)}
      />
      <QueryState query={query} loadingTitle="Loading assessments">
        {(page) => (
          <Table
            caption="Assessments"
            columns={COLUMNS}
            rows={page.items}
            getRowKey={(row) => String(row.assessment_id)}
            empty={
              <EmptyState
                title={archived ? 'No archived assessments' : 'No assessments yet'}
                description={
                  archived
                    ? undefined
                    : 'Create one, let the AI write the questions, review them, then invite candidates.'
                }
              />
            }
          />
        )}
      </QueryState>
    </div>
  );
};
