import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Alert } from '@careerline/ui/Alert';
import { Button, LINK_CLASS } from '@careerline/ui/Button';
import { QueryState } from '@careerline/ui/PageState';
import { Select } from '@careerline/ui/Select';
import { StatusLabel } from '@careerline/ui/StatusLabel';
import { Table, type TableColumn } from '@careerline/ui/Table';
import { describeError, formatDate, formatPercent } from '@careerline/shared';
import type { CandidateResult, OrgAssessmentDetail } from '@careerline/shared';
import { downloadFile } from '../../../../lib/api/download';
import { assessmentQueries, resultsCsvPath } from '../../api/assessments';

const minutes = (seconds: number | null) =>
  seconds === null ? '—' : `${Math.max(1, Math.round(seconds / 60))} min`;

const columns = (assessmentId: number): TableColumn<CandidateResult>[] => [
  {
    key: 'person',
    header: 'Candidate',
    render: (row) => (
      <Link to={`/assessments/${assessmentId}/results/${row.attempt_id}`} className={LINK_CLASS}>
        {row.full_name}
      </Link>
    ),
  },
  { key: 'version', header: 'Version', render: (row) => `v${row.version_no}` },
  {
    key: 'score',
    header: 'Score',
    align: 'right',
    render: (row) => (row.score === null ? '—' : formatPercent(row.score)),
  },
  {
    key: 'outcome',
    header: 'Outcome',
    render: (row) => {
      if (row.status === 'in_progress')
        return <StatusLabel status="warning">In progress</StatusLabel>;
      return row.passed ? (
        <StatusLabel status="success">Passed</StatusLabel>
      ) : (
        <StatusLabel status="neutral">Below pass mark</StatusLabel>
      );
    },
  },
  {
    key: 'skills',
    header: 'By skill',
    render: (row) =>
      row.skills.length === 0
        ? '—'
        : row.skills
            .map((skill) => `${skill.skill_name} ${Math.round(skill.percentage)}%`)
            .join(', '),
  },
  { key: 'time', header: 'Time taken', render: (row) => minutes(row.duration_seconds) },
  {
    key: 'finished',
    header: 'Finished',
    render: (row) => (row.submitted_at ? formatDate(row.submitted_at) : '—'),
  },
];

// Every candidate's result side by side, best first; filter to one version to compare like with like
export const ResultsPanel = ({ assessment }: { readonly assessment: OrgAssessmentDetail }) => {
  const [versionId, setVersionId] = useState<number | null>(null);
  const query = useQuery(assessmentQueries.results(assessment.assessment_id, versionId));
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<unknown>();

  const exportCsv = async () => {
    setExporting(true);
    setExportError(undefined);
    try {
      await downloadFile(
        await resultsCsvPath(assessment.assessment_id, versionId),
        'assessment-results.csv',
      );
    } catch (caught) {
      setExportError(caught);
    } finally {
      setExporting(false);
    }
  };

  return (
    <div className="flex flex-col gap-6">
      <div className="flex flex-wrap items-end justify-between gap-4">
        <div className="w-full sm:w-64">
          <Select
            label="Version"
            options={[
              { value: '', label: 'All versions' },
              ...assessment.versions.map((version) => ({
                value: String(version.version_id),
                label: `Version ${version.version_no}`,
              })),
            ]}
            value={versionId === null ? '' : String(versionId)}
            onChange={(event) =>
              setVersionId(event.target.value ? Number(event.target.value) : null)
            }
          />
        </div>
        <Button variant="secondary" isLoading={exporting} onClick={() => void exportCsv()}>
          Export CSV
        </Button>
      </div>
      {exportError !== undefined && <Alert variant="error">{describeError(exportError)}</Alert>}
      <QueryState query={query} loadingTitle="Loading results">
        {(page) => (
          <Table
            caption="Candidate results"
            columns={columns(assessment.assessment_id)}
            rows={page.items}
            getRowKey={(row) => String(row.attempt_id)}
            empty={<p className="p-4 text-[15px] text-slate-600">No one has started yet.</p>}
          />
        )}
      </QueryState>
    </div>
  );
};
