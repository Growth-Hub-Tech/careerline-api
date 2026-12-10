import { useState } from 'react';
import { useQueries, useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Button } from '@careerline/ui/Button';
import { QueryState } from '@careerline/ui/PageState';
import { Select } from '@careerline/ui/Select';
import type { AuditSummary, Heatmap, HeatmapCell, TeamMember } from '../../../lib/api';
import { combineResults } from '../../../lib/api/queries';
import { organisationQueries } from '../api/organisation';
import { heatmapCsv, heatmapScore as score } from '../lib/heatmapCsv';
import { SCORE_BANDS, scoreBand, type ScoreBand } from '../lib/scoreBand';
import { departmentOf } from '../lib/summary';

const ALL = '';

const COLOURS: Record<ScoreBand, string> = {
  excellent: 'bg-teal-600 text-white',
  good: 'bg-indigo-600 text-white',
  average: 'bg-terracotta-600 text-white',
  below: 'bg-amber-600 text-slate-950',
};

const downloadFile = (name: string, text: string) => {
  const url = URL.createObjectURL(new Blob([text], { type: 'text/csv' }));
  const link = document.createElement('a');
  link.href = url;
  link.download = name;
  link.click();
  URL.revokeObjectURL(url);
};

const Cell = ({ cell, skill }: { cell: HeatmapCell | undefined; skill: string }) => (
  <td className="px-2 py-3 text-center sm:px-4">
    {cell && cell.average_score !== null ? (
      <span
        className={`inline-flex h-14 w-full max-w-30 min-w-20 items-center justify-center rounded-lg text-[20px] font-semibold ${COLOURS[scoreBand(cell.average_score)]}`}
      >
        {score(cell)}
        <span className="sr-only"> in {skill}</span>
      </span>
    ) : (
      <span className="inline-flex h-14 w-full max-w-30 min-w-20 items-center justify-center rounded-lg bg-slate-100 text-[13px] text-slate-500">
        Not tested
      </span>
    )}
  </td>
);

const Grid = ({ heatmap }: { heatmap: Heatmap }) => (
  <div className="relative w-full overflow-x-auto">
    <table className="w-full border-collapse text-[14px]">
      <caption className="sr-only">Scores by employee and skill</caption>
      <thead>
        <tr>
          <th
            scope="col"
            className="py-4 pr-4 text-left text-[18px] font-medium text-slate-950 sm:text-[20px]"
          >
            Employee
          </th>
          {heatmap.skills.map((skill) => (
            <th
              key={skill.skill_id}
              scope="col"
              className="px-2 py-4 text-center text-[16px] font-medium text-slate-950 sm:px-4 sm:text-[20px]"
            >
              {skill.skill_name}
            </th>
          ))}
        </tr>
      </thead>
      <tbody>
        {heatmap.rows.map((row) => (
          <tr key={row.key}>
            <th
              scope="row"
              className="py-3 pr-4 text-left text-[17px] font-medium text-slate-950 sm:text-[19px]"
            >
              <Link
                to={`/team/members/${row.key}`}
                className="rounded-sm hover:text-indigo-700 hover:underline focus-ring"
              >
                {row.label}
              </Link>
            </th>
            {heatmap.skills.map((skill) => (
              <Cell
                key={skill.skill_id}
                skill={skill.skill_name}
                cell={row.cells.find((item) => item.skill_id === skill.skill_id)}
              />
            ))}
          </tr>
        ))}
      </tbody>
    </table>
  </div>
);

const Key = () => (
  <div className="flex flex-wrap items-center gap-x-6 gap-y-3 text-[13px] text-slate-700">
    <p className="rounded-lg bg-indigo-200 px-3 py-2 text-[15px] font-semibold text-slate-700">
      KEY:
    </p>
    <ul className="flex flex-wrap gap-x-5 gap-y-2">
      {SCORE_BANDS.map(({ band, label, range }) => (
        <li key={band} className="flex items-center gap-2">
          <span aria-hidden="true" className={`size-5 rounded-sm ${COLOURS[band].split(' ')[0]}`} />
          {label}: {range}
        </li>
      ))}
    </ul>
  </div>
);

const onlyDepartment = (heatmap: Heatmap, members: readonly TeamMember[], department: string) => {
  if (department === ALL) return heatmap;
  const ids = new Set(
    members.filter((member) => departmentOf(member) === department).map((m) => String(m.member_id)),
  );
  return { ...heatmap, rows: heatmap.rows.filter((row) => ids.has(row.key)) };
};

interface HeatmapViewProps {
  readonly audits: readonly AuditSummary[];
  readonly members: readonly TeamMember[];
  readonly department: string;
  readonly onDepartment: (department: string) => void;
}

const HeatmapView = ({ audits, members, department, onDepartment }: HeatmapViewProps) => {
  const [auditId, setAuditId] = useState<number>();
  const heatmap = useQuery(organisationQueries.heatmap('member', auditId));
  const departments = [...new Set(members.map(departmentOf))].sort();

  return (
    <>
      <div className="grid gap-4 sm:max-w-[560px] sm:grid-cols-2">
        <Select
          label="Department"
          options={[
            { value: ALL, label: 'All departments' },
            ...departments.map((name) => ({ value: name, label: name })),
          ]}
          value={department}
          onChange={(event) => onDepartment(event.target.value)}
        />
        <Select
          label="Audit"
          options={[
            { value: '', label: 'All results' },
            ...audits.map((audit) => ({ value: String(audit.audit_id), label: audit.name })),
          ]}
          value={auditId === undefined ? '' : String(auditId)}
          onChange={(event) =>
            setAuditId(event.target.value === '' ? undefined : Number(event.target.value))
          }
        />
      </div>
      <Key />
      <QueryState query={heatmap} loadingTitle="Loading the heatmap">
        {(data) => {
          const shown = onlyDepartment(data, members, department);
          return shown.rows.length === 0 ? (
            <p className="text-[15px] text-slate-600">
              No results yet. Start an audit to fill the heatmap.
            </p>
          ) : (
            <>
              <Grid heatmap={shown} />
              <Button
                variant="transparent"
                border="solid"
                fullWidth={false}
                className="self-start"
                onClick={() => downloadFile('team-heatmap.csv', heatmapCsv(shown, 'Employee'))}
              >
                Download CSV
              </Button>
            </>
          );
        }}
      </QueryState>
    </>
  );
};

export const TeamHeatmap = () => {
  const team = useQueries({
    queries: [organisationQueries.audits(), organisationQueries.members()],
    combine: combineResults,
  });
  const [department, setDepartment] = useState(ALL);

  return (
    <div className="flex w-full max-w-[1280px] flex-col gap-8 px-5 py-10 sm:px-12 lg:px-[90px]">
      <header className="flex flex-col gap-4">
        <h1 className="text-[30px] leading-[1.2] font-semibold text-slate-950 sm:text-[38px]">
          Capability Heatmap{department === ALL ? '' : ` - ${department}`}
        </h1>
        <p className="max-w-[80ch] text-[16px] text-slate-950">
          Individual employee scores based on the skills their roles need, measured against the
          global standard for their roles.
        </p>
      </header>
      <QueryState query={team} loadingTitle="Loading the heatmap">
        {([audits, members]) => (
          <HeatmapView
            audits={audits}
            members={members}
            department={department}
            onDepartment={setDepartment}
          />
        )}
      </QueryState>
    </div>
  );
};
