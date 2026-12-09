import type { TeamMember } from '../../../lib/api';

export const NO_DEPARTMENT = 'No department';

export interface StatusCounts {
  readonly total: number;
  readonly completed: number;
  readonly inProgress: number;
  /** Sent a test, not started yet */
  readonly pending: number;
  readonly notInvited: number;
}

export interface DepartmentSummary extends StatusCounts {
  readonly department: string;
  readonly members: readonly TeamMember[];
}

export const departmentOf = (member: TeamMember) => member.department?.trim() || NO_DEPARTMENT;

export const countStatuses = (members: readonly TeamMember[]): StatusCounts => ({
  total: members.length,
  completed: members.filter((member) => member.status === 'completed').length,
  inProgress: members.filter((member) => member.status === 'in_progress').length,
  pending: members.filter((member) => member.status === 'invited').length,
  notInvited: members.filter((member) => member.status === 'not_invited').length,
});

// One row per department, in alphabetical order, with "No department" last
export const summariseDepartments = (
  members: readonly TeamMember[],
): readonly DepartmentSummary[] => {
  const groups = new Map<string, TeamMember[]>();
  members.forEach((member) => {
    const department = departmentOf(member);
    groups.set(department, [...(groups.get(department) ?? []), member]);
  });

  return [...groups.entries()]
    .sort(([a], [b]) => (a === NO_DEPARTMENT ? 1 : b === NO_DEPARTMENT ? -1 : a.localeCompare(b)))
    .map(([department, people]) => ({ department, members: people, ...countStatuses(people) }));
};

export const percentOf = (part: number, whole: number) =>
  whole === 0 ? 0 : Math.round((part / whole) * 100);
