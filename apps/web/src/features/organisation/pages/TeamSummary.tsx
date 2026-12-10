import { Fragment, useId, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { LuChevronDown, LuSearch } from 'react-icons/lu';
import { QueryState } from '@careerline/ui/PageState';
import { StatusLabel } from '@careerline/ui/StatusLabel';
import type { TeamMember } from '../../../lib/api';
import { organisationQueries } from '../api/organisation';
import { MEMBER_STATUS } from '../lib/labels';
import { useOrganisationCan } from '../lib/permissions';
import {
  countStatuses,
  percentOf,
  summariseDepartments,
  type DepartmentSummary,
} from '../lib/summary';

const COLUMNS = ['Department', 'Staff', 'Completed', 'In Progress', 'Pending', 'Not invited'];

const shown = (count: number) => (count === 0 ? 'None' : count);

const Stat = ({ label, value }: { label: string; value: string | number }) => (
  <div className="flex flex-col items-center gap-1 rounded-lg border border-indigo-300 bg-white px-4 py-4 shadow-[0_4px_8px_rgba(32,37,49,0.15)]">
    <p className="text-[14px] text-slate-700">{label}</p>
    <p className="text-[44px] leading-tight font-bold text-slate-600">{value}</p>
  </div>
);

interface FiltersProps {
  readonly departments: readonly DepartmentSummary[];
  readonly hidden: ReadonlySet<string>;
  readonly onToggle: (department: string) => void;
  readonly members: readonly TeamMember[];
}

const Filters = ({ departments, hidden, onToggle, members }: FiltersProps) => {
  const departmentsId = useId();
  const statusId = useId();
  const counts = countStatuses(members);
  const statuses = [
    ['Completed', counts.completed],
    ['In Progress', counts.inProgress],
    ['Pending', counts.pending],
    ['Not invited', counts.notInvited],
  ] as const;

  return (
    <aside className="flex flex-col gap-10 rounded-xl bg-teal-700 px-6 py-8 text-white lg:w-[272px] lg:shrink-0 lg:rounded-none lg:py-24">
      <fieldset className="flex flex-col gap-5">
        <legend id={departmentsId} className="mb-5 text-[24px] font-semibold">
          Department
        </legend>
        {departments.map(({ department }) => (
          <label key={department} className="flex cursor-pointer items-center gap-5 text-[16px]">
            <input
              type="checkbox"
              checked={!hidden.has(department)}
              onChange={() => onToggle(department)}
              className="size-4 shrink-0 cursor-pointer accent-white"
            />
            {department}
          </label>
        ))}
      </fieldset>

      <section aria-labelledby={statusId} className="flex flex-col gap-4">
        <h2 id={statusId} className="text-[24px] font-semibold">
          Assessment Status
        </h2>
        <dl className="grid grid-cols-[1fr_auto] gap-x-6 gap-y-3 text-[15px]">
          {statuses.map(([label, count]) => (
            <Fragment key={label}>
              <dt>{label}</dt>
              <dd>({count})</dd>
            </Fragment>
          ))}
        </dl>
      </section>
    </aside>
  );
};

const People = ({ members }: { members: readonly TeamMember[] }) => (
  <ul className="flex flex-col divide-y divide-slate-200 bg-white px-4">
    {members.map((member) => (
      <li key={member.member_id} className="flex flex-wrap items-center justify-between gap-3 py-3">
        <span className="flex flex-col">
          <Link
            to={`/team/members/${member.member_id}`}
            className="font-medium text-indigo-700 underline hover:text-indigo-900"
          >
            {member.full_name}
          </Link>
          <span className="text-[13px] text-slate-500">{member.role_title}</span>
        </span>
        <StatusLabel status={MEMBER_STATUS[member.status].tone}>
          {MEMBER_STATUS[member.status].label}
        </StatusLabel>
      </li>
    ))}
  </ul>
);

const Summary = ({ members }: { members: readonly TeamMember[] }) => {
  const searchId = useId();
  const departments = summariseDepartments(members);
  const [hidden, setHidden] = useState<ReadonlySet<string>>(new Set());
  const [search, setSearch] = useState('');
  const [open, setOpen] = useState<string | null>(null);

  const toggle = (department: string) =>
    setHidden((current) => {
      const next = new Set(current);
      if (next.has(department)) next.delete(department);
      else next.add(department);
      return next;
    });

  const term = search.trim().toLowerCase();
  const rows = departments.filter(
    (row) => !hidden.has(row.department) && row.department.toLowerCase().includes(term),
  );
  const counts = countStatuses(members);

  return (
    <div className="flex min-w-0 flex-col lg:min-h-full lg:flex-row">
      <Filters departments={departments} hidden={hidden} onToggle={toggle} members={members} />

      <div className="flex min-w-0 flex-1 flex-col gap-10 px-5 py-10 sm:px-8 lg:px-9 lg:py-16">
        <header className="flex flex-col gap-2">
          <h1 className="text-[32px] leading-[1.15] font-bold text-slate-700 sm:text-[48px]">
            Staff Skills Assessment summary
          </h1>
          <p className="text-[16px] font-semibold text-slate-500">
            Follow your staff’s tests, spot the gaps and send tests across departments.
          </p>
        </header>

        <div className="grid grid-cols-2 gap-4 lg:grid-cols-4 lg:gap-10">
          <Stat label="Total Staff" value={counts.total} />
          <Stat
            label="Assessment Completed"
            value={`${percentOf(counts.completed, counts.total)}%`}
          />
          <Stat label="In Progress" value={counts.inProgress} />
          <Stat label="Pending Test" value={counts.pending} />
        </div>

        <section className="flex min-w-0 flex-col gap-6 rounded-3xl bg-slate-50 p-3 sm:p-4">
          <div className="flex justify-end">
            <label htmlFor={searchId} className="sr-only">
              Search department
            </label>
            <div className="relative w-full sm:max-w-[430px]">
              <LuSearch
                size={16}
                aria-hidden="true"
                className="absolute top-1/2 left-4 -translate-y-1/2 text-slate-500"
              />
              <input
                id={searchId}
                type="search"
                value={search}
                onChange={(event) => setSearch(event.target.value)}
                placeholder="Search department"
                className="h-9 w-full rounded-full border border-indigo-600 bg-white pr-4 pl-10 text-[15px] text-slate-800 placeholder:text-slate-500 focus:ring-3 focus:ring-indigo-100 focus:outline-none"
              />
            </div>
          </div>

          <div className="relative overflow-x-auto">
            <table className="w-full min-w-[720px] border-collapse border border-indigo-600 text-left">
              <caption className="sr-only">Tests by department</caption>
              <thead>
                <tr className="border-b border-indigo-600">
                  {COLUMNS.map((column) => (
                    <th
                      key={column}
                      scope="col"
                      className="px-3 py-3 text-[18px] font-semibold text-slate-700"
                    >
                      {column}
                    </th>
                  ))}
                  <th scope="col">
                    <span className="sr-only">Staff list</span>
                  </th>
                </tr>
              </thead>
              <tbody>
                {rows.length === 0 && (
                  <tr>
                    <td colSpan={COLUMNS.length + 1} className="px-3 py-6 text-slate-600">
                      No department matches.
                    </td>
                  </tr>
                )}
                {rows.map((row) => {
                  const isOpen = open === row.department;
                  return (
                    <Fragment key={row.department}>
                      <tr className="border-b border-indigo-600 text-[18px] text-slate-600">
                        <th scope="row" className="px-3 py-3 text-left font-normal">
                          {row.department}
                        </th>
                        <td className="px-3 py-3">{row.total}</td>
                        <td className="px-3 py-3">{shown(row.completed)}</td>
                        <td className="px-3 py-3">{shown(row.inProgress)}</td>
                        <td className="px-3 py-3">{shown(row.pending)}</td>
                        <td className="px-3 py-3">{shown(row.notInvited)}</td>
                        <td className="px-2 py-3 text-right">
                          <button
                            type="button"
                            aria-expanded={isOpen}
                            onClick={() => setOpen(isOpen ? null : row.department)}
                            className="inline-flex cursor-pointer items-center gap-1 rounded-md bg-teal-300 px-2 py-1 text-[12px] font-medium text-teal-950 hover:bg-teal-400 focus-ring"
                          >
                            {isOpen ? 'Close' : 'Expand'}
                            <span className="sr-only"> {row.department}</span>
                            <LuChevronDown
                              size={12}
                              aria-hidden="true"
                              className={isOpen ? 'rotate-180' : ''}
                            />
                          </button>
                        </td>
                      </tr>
                      {isOpen && (
                        <tr className="border-b border-indigo-600">
                          <td colSpan={COLUMNS.length + 1} className="p-0">
                            <People members={row.members} />
                          </td>
                        </tr>
                      )}
                    </Fragment>
                  );
                })}
              </tbody>
            </table>
          </div>
        </section>
      </div>
    </div>
  );
};

export const TeamSummary = () => {
  const members = useQuery(organisationQueries.members());
  const canManageTeam = useOrganisationCan('organisation.team.manage');

  return (
    <div className="flex w-full min-w-0 flex-1 flex-col">
      <QueryState query={members} loadingTitle="Loading your staff" errorClassName="m-8">
        {(list) =>
          list.length === 0 ? (
            <div className="flex flex-col gap-4 px-5 py-10 sm:px-12">
              <h1 className="page-title">Staff Skills Assessment summary</h1>
              <p className="text-[15px] text-slate-600">
                Upload your staff list to see the summary.
              </p>
              {canManageTeam && (
                <Link to="/team/import" className="w-fit font-medium text-indigo-700 underline">
                  Upload staff list
                </Link>
              )}
            </div>
          ) : (
            <Summary members={list} />
          )
        }
      </QueryState>
    </div>
  );
};
