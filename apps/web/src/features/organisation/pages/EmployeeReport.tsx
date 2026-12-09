import { useQueries } from '@tanstack/react-query';
import { useId, useState, type ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, Navigate, useParams } from 'react-router-dom';
import { LuCircleCheck, LuTriangleAlert } from 'react-icons/lu';
import { DecisionNote } from '@careerline/ui/DecisionNote';
import { QueryState } from '@careerline/ui/PageState';
import { ProgrammeCard } from '../../../components/ProgrammeCard';
import { StatusLabel } from '@careerline/ui/StatusLabel';
import type { HeatmapCell, JobTitle, RoleSkill, Target, TeamMember } from '../../../lib/api';
import { Select } from '@careerline/ui/Select';
import { combineResults, programmeQueries, roleQueries } from '../../../lib/api/queries';
import { organisationQueries } from '../api/organisation';
import { MEMBER_STATUS } from '../lib/labels';
import { compareToStandard, levelForTitle } from '../lib/levels';
import { recommendationFor, summariseMember } from '../lib/memberSummary';
import { firstNameOf, formatPercent } from '@careerline/shared';
import { LEVEL_LABELS } from '../../../lib/tests/catalog';

interface SkillRowProps {
  readonly skill: RoleSkill;
  readonly cell: HeatmapCell | undefined;
  readonly target: Target | undefined;
  readonly title: JobTitle | undefined;
}

const SkillRow = ({ skill, cell, target, title }: SkillRowProps) => {
  const level = cell?.level ?? null;
  const current =
    level && cell?.average_score !== null && cell?.average_score !== undefined
      ? `${LEVEL_LABELS[level]} (${Math.round(cell.average_score)})`
      : 'Not tested yet';

  return (
    <tr className="border-t border-slate-100">
      <th scope="row" className="px-4 py-3 text-left font-medium text-slate-800">
        {skill.skill_name}
      </th>
      <td className="px-4 py-3 text-slate-800">{current}</td>
      <td className="px-4 py-3 text-slate-800">{compareToStandard(level, skill.target_level)}</td>
      <td className="px-4 py-3 text-slate-800">
        {target ? compareToStandard(level, target.target_level) : 'No target set'}
      </td>
      {title && (
        <td className="px-4 py-3 text-slate-800">
          {compareToStandard(level, levelForTitle(skill.target_level, title.expected_level))}
        </td>
      )}
    </tr>
  );
};

const ERROR_SPACING = 'mx-5 my-10 sm:mx-20';

const initialsOf = (name: string) =>
  name
    .split(/\s+/)
    .filter(Boolean)
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase())
    .join('');

interface PointsProps {
  readonly title: string;
  readonly items: readonly string[];
  readonly empty: string;
  readonly tone: 'strength' | 'gap';
}

const Points = ({ title, items, empty, tone }: PointsProps) => {
  const headingId = useId();
  const Icon = tone === 'strength' ? LuCircleCheck : LuTriangleAlert;

  return (
    <section
      aria-labelledby={headingId}
      className="flex flex-col gap-5 rounded-lg border border-indigo-300 bg-white px-6 py-6 shadow-[0_4px_8px_rgba(32,37,49,0.12)]"
    >
      <h2
        id={headingId}
        className={`text-[24px] font-semibold ${tone === 'strength' ? 'text-teal-600' : 'text-terracotta-600'}`}
      >
        {title}
      </h2>
      {items.length === 0 ? (
        <p className="text-[16px] text-slate-600">{empty}</p>
      ) : (
        <ul className="flex flex-col gap-5">
          {items.map((item) => (
            <li key={item} className="flex items-start gap-4 text-[16px] text-slate-800">
              <Icon
                size={20}
                aria-hidden="true"
                className={`mt-0.5 shrink-0 ${tone === 'strength' ? 'text-teal-600' : 'text-terracotta-800'}`}
              />
              {item}
            </li>
          ))}
        </ul>
      )}
    </section>
  );
};

const InfoLine = ({ label, children }: { label: string; children: ReactNode }) => (
  <p className="text-[16px] text-white">
    {label}: {children}
  </p>
);

interface MemberReportProps {
  readonly person: TeamMember;
  readonly cells: readonly HeatmapCell[];
  readonly targets: readonly Target[];
}

// The person's role says which skills to show and which programmes close the gaps
const MemberReport = ({ person, cells, targets }: MemberReportProps) => {
  const titleId = useId();
  const { data: titles = [] } = useQuery(roleQueries.titles());
  const [titleName, setTitleName] = useState<string>();
  const title =
    titles.find((item) => item.name === titleName) ??
    titles.find((item) => item.expected_level === 'MID');
  const role = useQueries({
    queries: [roleQueries.detail(person.role_id), programmeQueries.forRole(person.role_id)],
    combine: combineResults,
  });

  return (
    <QueryState query={role} loadingTitle="Loading the report" errorClassName={ERROR_SPACING}>
      {([{ skills }, programmes]) => {
        const summary = summariseMember(skills, cells);
        const firstName = firstNameOf(person.full_name) || person.full_name;

        return (
          <div className="flex w-full max-w-[1280px] flex-col gap-12 px-5 py-10 sm:px-12 lg:px-20">
            <Link
              to="/team/heatmap"
              className="w-fit text-[14px] font-medium text-indigo-700 underline hover:text-indigo-900"
            >
              Back to the heatmap
            </Link>

            <div className="grid gap-6 md:grid-cols-[240px_1fr] xl:grid-cols-[240px_1fr_300px] xl:gap-14">
              <span
                aria-hidden="true"
                className="hidden size-[240px] items-center justify-center rounded-[64px] bg-terracotta-300 text-[72px] font-semibold text-terracotta-900 md:flex"
              >
                {initialsOf(person.full_name)}
              </span>
              <div className="flex flex-col justify-center gap-4 rounded-2xl bg-teal-600 px-6 py-8 sm:px-10">
                <h1 className="text-[24px] font-semibold text-white">Name: {person.full_name}</h1>
                <InfoLine label="Department">{person.department || 'Not set'}</InfoLine>
                <InfoLine label="Role">{person.role_title}</InfoLine>
                <InfoLine label="Email">{person.email}</InfoLine>
                <StatusLabel status={MEMBER_STATUS[person.status].tone} className="w-fit">
                  {MEMBER_STATUS[person.status].label}
                </StatusLabel>
              </div>
              <div className="flex flex-col items-center justify-center gap-8 rounded-2xl bg-teal-600 px-6 py-8 md:col-span-2 xl:col-span-1">
                <p className="text-[16px] font-semibold tracking-wide text-white uppercase">
                  Overall score
                </p>
                <p className="text-[64px] leading-none font-bold text-white">
                  {summary.overall === null ? '—' : formatPercent(summary.overall)}
                </p>
                {summary.overall === null && (
                  <p className="text-[14px] text-white">Not tested yet</p>
                )}
              </div>
            </div>

            <div className="grid gap-8 md:grid-cols-2 lg:gap-60">
              <Points
                title="Strengths"
                items={summary.strengths}
                empty="No skill meets the standard yet."
                tone="strength"
              />
              <Points
                title="Areas to develop"
                items={summary.gaps}
                empty="No gaps in the skills tested so far."
                tone="gap"
              />
            </div>

            <section className="flex flex-col gap-6 rounded-3xl bg-amber-200 px-6 py-10 sm:px-[70px]">
              <h2 className="text-[28px] font-semibold text-slate-800 sm:text-[34px]">
                Recommendation
              </h2>
              <p className="text-[16px] leading-[1.6] text-slate-700">
                {recommendationFor(firstName, summary.gaps, programmes[0])}
              </p>
            </section>

            <section className="flex flex-col gap-4">
              <h2 className="text-[20px] font-bold text-slate-800">Skill by skill</h2>
              {title && (
                <div className="flex flex-col gap-2 sm:max-w-[360px]">
                  <Select
                    id={titleId}
                    label={`Compare with ${firstName}’s title`}
                    options={titles.map((item) => ({ value: item.name, label: item.name }))}
                    value={title.name}
                    onChange={(event) => setTitleName(event.target.value)}
                  />
                  <p className="text-[13px] text-slate-600">{title.description}</p>
                </div>
              )}
              <div className="w-full overflow-x-auto rounded-lg border border-slate-200 bg-white">
                <table className="w-full border-collapse text-[14px]">
                  <caption className="sr-only">Skills against standards</caption>
                  <thead className="bg-gray-50 text-left text-[13px] text-slate-700">
                    <tr>
                      <th scope="col" className="px-4 py-3 font-semibold">
                        Skill
                      </th>
                      <th scope="col" className="px-4 py-3 font-semibold">
                        Current level
                      </th>
                      <th scope="col" className="px-4 py-3 font-semibold">
                        Role standard
                      </th>
                      <th scope="col" className="px-4 py-3 font-semibold">
                        Company target
                      </th>
                      {title && (
                        <th scope="col" className="px-4 py-3 font-semibold">
                          Expected for {title.name}
                        </th>
                      )}
                    </tr>
                  </thead>
                  <tbody>
                    {skills.map((skill) => (
                      <SkillRow
                        key={skill.skill_id}
                        skill={skill}
                        cell={cells.find((item) => item.skill_id === skill.skill_id)}
                        target={targets.find((item) => item.skill_id === skill.skill_id)}
                        title={title}
                      />
                    ))}
                  </tbody>
                </table>
              </div>
            </section>

            {programmes.length > 0 && (
              <section className="flex flex-col gap-4">
                <h2 className="text-[20px] font-bold text-slate-800">
                  Programmes that close the gaps
                </h2>
                <div className="grid gap-4 md:grid-cols-2 lg:grid-cols-3">
                  {programmes.map((programme) => (
                    <ProgrammeCard
                      key={programme.programme_id}
                      programme={programme}
                      headingLevel={3}
                    />
                  ))}
                </div>
              </section>
            )}

            <DecisionNote benchmark="Each skill is compared three ways: with the global standard for the role (set at its mid title), with your company target, and with what the chosen title expects. Strengths meet the role standard, or your company target where you set one." />
          </div>
        );
      }}
    </QueryState>
  );
};

const MemberDetails = ({ id }: { id: number }) => {
  const team = useQueries({
    queries: [
      organisationQueries.members(),
      organisationQueries.heatmap('member'),
      organisationQueries.targets(),
    ],
    combine: combineResults,
  });

  return (
    <QueryState query={team} loadingTitle="Loading the report" errorClassName={ERROR_SPACING}>
      {([members, heatmap, targets]) => {
        const person = members.find((item) => item.member_id === id);
        if (!person) return <Navigate to="/page-not-found" replace />;

        return (
          <MemberReport
            person={person}
            cells={heatmap.rows.find((item) => item.key === String(id))?.cells ?? []}
            targets={targets.items.filter((item) => item.role_id === person.role_id)}
          />
        );
      }}
    </QueryState>
  );
};

export const EmployeeReport = () => {
  const { memberId } = useParams();
  const id = Number(memberId);

  if (!Number.isInteger(id) || id <= 0) {
    return <Navigate to="/page-not-found" replace />;
  }

  return <MemberDetails key={id} id={id} />;
};
