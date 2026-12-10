import type { TeamMember } from '../../../lib/api';
import { countStatuses, NO_DEPARTMENT, percentOf, summariseDepartments } from './summary';

const person = (
  memberId: number,
  department: string | null,
  status: TeamMember['status'],
): TeamMember => ({
  member_id: memberId,
  full_name: `Person ${memberId}`,
  email: `p${memberId}@example.com`,
  department,
  role_id: 1,
  role_title: 'Backend Developer',
  status,
  latest_level: null,
});

const TEAM = [
  person(1, 'Engineering', 'completed'),
  person(2, 'Engineering', 'in_progress'),
  person(3, 'Finance', 'invited'),
  person(4, null, 'not_invited'),
  person(5, ' ', 'completed'),
];

describe('countStatuses', () => {
  it('counts each status', () => {
    expect(countStatuses(TEAM)).toEqual({
      total: 5,
      completed: 2,
      inProgress: 1,
      pending: 1,
      notInvited: 1,
    });
  });
});

describe('summariseDepartments', () => {
  it('groups people by department, with no department last', () => {
    const rows = summariseDepartments(TEAM);

    expect(rows.map((row) => row.department)).toEqual(['Engineering', 'Finance', NO_DEPARTMENT]);
    expect(rows[0]).toMatchObject({ total: 2, completed: 1, inProgress: 1 });
    expect(rows[2].members.map((member) => member.member_id)).toEqual([4, 5]);
  });

  it('is empty without people', () => {
    expect(summariseDepartments([])).toEqual([]);
  });
});

describe('percentOf', () => {
  it('rounds to a whole percentage', () => {
    expect(percentOf(2, 3)).toBe(67);
  });

  it('is 0 when there is nothing to count', () => {
    expect(percentOf(0, 0)).toBe(0);
  });
});
