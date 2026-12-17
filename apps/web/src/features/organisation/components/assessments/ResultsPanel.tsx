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
import { MAX_COMPARED, MIN_COMPARED, skillLine } from '../../lib/assessments';

const minutes = (seconds: number | null) =>
  seconds === null ? '—' : `${Math.max(1, Math.round(seconds / 60))} min`;

interface Picking {
  readonly picked: readonly number[];
  readonly toggle: (attemptId: number) => void;
}

const pickColumn = ({ picked, toggle }: Picking): TableColumn<CandidateResult> => ({
  key: 'pick',
  header: 'Compare',
  render: (row) =>
    row.status === 'submitted' && (
      <input
        type="checkbox"
        className="size-4 accent-slate-900"
        aria-label={`Compare ${row.full_name}`}
        checked={picked.includes(row.attempt_id)}
        disabled={!picked.includes(row.attempt_id) && picked.length >= MAX_COMPARED}
        onChange={() => toggle(row.attempt_id)}
      />
    ),
});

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
        : row.skills.map((skill) => `${skill.skill_name} ${skillLine(skill)}`).join(', '),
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
  const [picked, setPicked] = useState<readonly number[]>([]);
  const query = useQuery(assessmentQueries.results(assessment.assessment_id, versionId));
  const [exporting, setExporting] = useState(false);
  const [exportError, setExportError] = useState<unknown>();

  const toggle = (attemptId: number) =>
    setPicked((current) =>
      current.includes(attemptId)
        ? current.filter((id) => id !== attemptId)
        : [...current, attemptId],
    );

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
            onChange={(event) => {
              setVersionId(event.target.value ? Number(event.target.value) : null);
              setPicked([]);
            }}
          />
        </div>
        <div className="flex flex-wrap gap-3">
          {versionId !== null && picked.length >= MIN_COMPARED && (
            <Link
              to={`/assessments/${assessment.assessment_id}/compare?ids=${picked.join(',')}`}
              className={`self-center text-[15px] ${LINK_CLASS}`}
            >
              Compare {picked.length} results
            </Link>
          )}
          <Button variant="secondary" isLoading={exporting} onClick={() => void exportCsv()}>
            Export CSV
          </Button>
        </div>
      </div>
      <p className="text-[14px] text-slate-600">
        {versionId === null
          ? `Pick a version to compare ${MIN_COMPARED} to ${MAX_COMPARED} of its finished results.`
          : `Tick ${MIN_COMPARED} to ${MAX_COMPARED} finished results to compare them.`}
      </p>
      {exportError !== undefined && <Alert variant="error">{describeError(exportError)}</Alert>}
      <QueryState query={query} loadingTitle="Loading results">
        {(page) => (
          <Table
            caption="Candidate results"
            columns={
              versionId === null
                ? columns(assessment.assessment_id)
                : [pickColumn({ picked, toggle }), ...columns(assessment.assessment_id)]
            }
            rows={page.items}
            getRowKey={(row) => String(row.attempt_id)}
            empty={<p className="p-4 text-[15px] text-slate-600">No one has started yet.</p>}
          />
        )}
      </QueryState>
    </div>
  );
};
