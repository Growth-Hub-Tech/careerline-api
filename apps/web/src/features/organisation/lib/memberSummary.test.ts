import type { HeatmapCell, ProgrammeSummary, RoleSkill } from '../../../lib/api';
import { recommendationFor, summariseMember } from './memberSummary';

const skill = (skillId: number, name: string): RoleSkill =>
  ({ skill_id: skillId, skill_name: name, target_level: 'MID' }) as RoleSkill;

const cell = (skillId: number, score: number | null, band: HeatmapCell['band']): HeatmapCell => ({
  skill_id: skillId,
  average_score: score,
  band,
  level: score === null ? null : 'MID',
  members_tested: score === null ? 0 : 1,
});

const SKILLS = [
  skill(1, 'Coding'),
  skill(2, 'Testing'),
  skill(3, 'System design'),
  skill(4, 'APIs'),
];

describe('summariseMember', () => {
  it('averages the tested skills and sorts them into strengths and gaps', () => {
    const summary = summariseMember(SKILLS, [
      cell(1, 90, 'strong'),
      cell(2, 55, 'weak'),
      cell(3, 65, 'developing'),
      cell(4, null, 'not_tested'),
    ]);

    expect(summary.overall).toBeCloseTo(70);
    expect(summary.strengths).toEqual(['Coding']);
    expect(summary.gaps).toEqual(['Testing', 'System design']);
  });

  it('has no overall score before any result', () => {
    expect(summariseMember(SKILLS, [])).toEqual({ overall: null, strengths: [], gaps: [] });
  });
});

describe('recommendationFor', () => {
  const programme = { name: 'Automated Testing', provider: 'Incubate' } as ProgrammeSummary;

  it('names the programme and the gaps', () => {
    expect(recommendationFor('Chidi', ['Testing', 'System design'], programme)).toBe(
      'Enrol Chidi in Incubate’s Automated Testing programme to work on Testing and System design and close these gaps.',
    );
  });

  it('says so when no programme matches', () => {
    expect(recommendationFor('Chidi', ['Testing'], undefined)).toBe(
      'Chidi needs to work on Testing. There is no programme matched to this role yet.',
    );
  });

  it('says so when there are no gaps', () => {
    expect(recommendationFor('Chidi', [], programme)).toBe(
      'Chidi meets the standard for this role in every skill tested so far.',
    );
  });
});
