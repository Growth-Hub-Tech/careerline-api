import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Button, LINK_CLASS } from '@careerline/ui/Button';
import { QueryState } from '@careerline/ui/PageState';
import { Select } from '@careerline/ui/Select';
import { StatusLabel } from '@careerline/ui/StatusLabel';
import { Table, type TableColumn } from '@careerline/ui/Table';
import { TextField } from '@careerline/ui/TextField';
import { formatDate, formatPercent } from '@careerline/shared';
import type { CandidateInvitation } from '@careerline/shared';
import { LEVEL_LABELS } from '../../../lib/tests/catalog';
import {
  CANDIDATES_PAGE_SIZE,
  assessmentQueries,
  candidateQueries,
  type CandidateFilters,
} from '../api/assessments';
import { INVITATION_STAGE } from '../lib/invitations';

const MONITORING: Record<NonNullable<CandidateInvitation['integrity_status']>, string> = {
  clear: 'Clear',
  warned: 'Warned',
  flagged: 'Flagged for review',
  disqualified: 'Disqualified',
};

const SORTS = [
  { value: 'newest', label: 'Newest invitation' },
  { value: 'oldest', label: 'Oldest invitation' },
  { value: 'name', label: 'Name' },
  { value: 'score', label: 'Highest score' },
];

const minutes = (seconds: number | null) =>
  seconds === null ? '—' : `${Math.max(1, Math.round(seconds / 60))} min`;

const COLUMNS: TableColumn<CandidateInvitation>[] = [
  {
    key: 'person',
    header: 'Candidate',
    render: (row) => (
      <span className="flex flex-col">
        <span className="font-medium">{row.full_name}</span>
        <span className="text-[13px] text-slate-600">{row.email}</span>
      </span>
    ),
  },
  {
    key: 'assessment',
    header: 'Assessment',
    render: (row) => (
      <Link to={`/assessments/${row.assessment_id}`} className={LINK_CLASS}>
        {row.assessment_name}
      </Link>
    ),
  },
  {
    key: 'stage',
    header: 'Status',
    render: (row) => (
      <StatusLabel status={INVITATION_STAGE[row.stage].tone}>
        {INVITATION_STAGE[row.stage].label}
      </StatusLabel>
    ),
  },
  {
    key: 'dates',
    header: 'Invited · accepted',
    render: (row) => (
      <span className="flex flex-col text-[13px]">
        <span>{formatDate(row.invited_at)}</span>
        <span className="text-slate-600">
          {row.accepted_at ? formatDate(row.accepted_at) : 'Not accepted'}
        </span>
      </span>
    ),
  },
  {
    key: 'times',
    header: 'Started · submitted',
    render: (row) => (
      <span className="flex flex-col text-[13px]">
        <span>{row.started_at ? formatDate(row.started_at, { withTime: true }) : '—'}</span>
        <span className="text-slate-600">
          {row.submitted_at ? formatDate(row.submitted_at, { withTime: true }) : '—'}
        </span>
      </span>
    ),
  },
  { key: 'duration', header: 'Time taken', render: (row) => minutes(row.duration_seconds) },
  {
    key: 'score',
    header: 'Score · level',
    align: 'right',
    render: (row) =>
      row.score === null ? (
        '—'
      ) : (
        <span className="flex flex-col items-end">
          <span>{formatPercent(row.score)}</span>
          {row.assessed_level && (
            <span className="text-[13px] text-slate-600">{LEVEL_LABELS[row.assessed_level]}</span>
          )}
        </span>
      ),
  },
  {
    key: 'monitoring',
    header: 'Monitoring',
    render: (row) => (row.integrity_status ? MONITORING[row.integrity_status] : '—'),
  },
  {
    key: 'result',
    header: 'Result',
    render: (row) =>
      row.result_available && row.attempt_id ? (
        <Link
          to={`/assessments/${row.assessment_id}/results/${row.attempt_id}`}
          className={LINK_CLASS}
        >
          Open
        </Link>
      ) : (
        'Not yet'
      ),
  },
];

const FIRST_PAGE: CandidateFilters = {
  q: '',
  stage: '',
  assessmentId: null,
  sort: 'newest',
  offset: 0,
};

// Everyone the organisation invited to an assessment, with how far each got
export const AssessmentCandidates = () => {
  const [filters, setFilters] = useState<CandidateFilters>(FIRST_PAGE);
  const query = useQuery(candidateQueries.list(filters));
  const assessments = useQuery(assessmentQueries.list(false));
  const change = (next: Partial<CandidateFilters>) =>
    setFilters((current) => ({ ...current, offset: 0, ...next }));

  return (
    <div className="flex w-full flex-col gap-6 px-5 py-10 sm:px-10">
      <div className="flex flex-col gap-1">
        <h1 className="page-title">Candidates</h1>
        <p className="text-[15px] text-slate-600">
          Everyone you invited to an assessment. Monitoring flags are evidence for review, not
          proof.
        </p>
      </div>

      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
        <TextField
          label="Search"
          placeholder="Name or email"
          value={filters.q}
          onChange={(event) => change({ q: event.target.value })}
        />
        <Select
          label="Status"
          placeholder="Any status"
          options={Object.entries(INVITATION_STAGE).map(([value, { label }]) => ({
            value,
            label,
          }))}
          value={filters.stage}
          onChange={(event) => change({ stage: event.target.value as CandidateFilters['stage'] })}
        />
        <Select
          label="Assessment"
          placeholder="Every assessment"
          options={(assessments.data?.items ?? []).map((item) => ({
            value: String(item.assessment_id),
            label: item.name,
          }))}
          value={filters.assessmentId ? String(filters.assessmentId) : ''}
          onChange={(event) => change({ assessmentId: Number(event.target.value) || null })}
        />
        <Select
          label="Sort by"
          options={SORTS}
          value={filters.sort}
          onChange={(event) => change({ sort: event.target.value as CandidateFilters['sort'] })}
        />
      </div>

      <QueryState query={query} loadingTitle="Loading candidates">
        {(page) => (
          <div className="flex flex-col gap-4">
            <Table
              caption="Candidates"
              columns={COLUMNS}
              rows={page.items}
              getRowKey={(row) => String(row.invitation_id)}
              empty={<p className="p-4 text-[15px] text-slate-600">No candidates match.</p>}
            />
            {page.total > CANDIDATES_PAGE_SIZE && (
              <div className="flex items-center gap-3 text-[14px] text-slate-600">
                <Button
                  variant="secondary"
                  fullWidth={false}
                  disabled={filters.offset === 0}
                  onClick={() =>
                    setFilters((f) => ({ ...f, offset: f.offset - CANDIDATES_PAGE_SIZE }))
                  }
                >
                  Previous
                </Button>
                {filters.offset + 1}–{Math.min(filters.offset + CANDIDATES_PAGE_SIZE, page.total)}{' '}
                of {page.total}
                <Button
                  variant="secondary"
                  fullWidth={false}
                  disabled={filters.offset + CANDIDATES_PAGE_SIZE >= page.total}
                  onClick={() =>
                    setFilters((f) => ({ ...f, offset: f.offset + CANDIDATES_PAGE_SIZE }))
                  }
                >
                  Next
                </Button>
              </div>
            )}
          </div>
        )}
      </QueryState>
    </div>
  );
};
