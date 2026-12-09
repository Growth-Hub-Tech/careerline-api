import type { HeatmapCell, ProgrammeSummary, RoleSkill } from '../../../lib/api';

export interface MemberSummary {
  /** Average of the tested skills, 0 to 100; null before any result */
  readonly overall: number | null;
  readonly strengths: readonly string[];
  readonly gaps: readonly string[];
}

// The role's skills, sorted into what meets the standard and what falls short of it
export const summariseMember = (
  skills: readonly RoleSkill[],
  cells: readonly HeatmapCell[],
): MemberSummary => {
  const tested = skills
    .map((skill) => ({ skill, cell: cells.find((item) => item.skill_id === skill.skill_id) }))
    .filter(({ cell }) => cell !== undefined && cell.average_score !== null);

  const scores = tested.map(({ cell }) => cell?.average_score ?? 0);
  const overall =
    scores.length === 0 ? null : scores.reduce((sum, score) => sum + score, 0) / scores.length;

  return {
    overall,
    strengths: tested
      .filter(({ cell }) => cell?.band === 'strong')
      .map(({ skill }) => skill.skill_name),
    gaps: tested
      .filter(({ cell }) => cell?.band === 'developing' || cell?.band === 'weak')
      .map(({ skill }) => skill.skill_name),
  };
};

const listOf = (items: readonly string[]) =>
  items.length <= 1
    ? (items[0] ?? '')
    : `${items.slice(0, -1).join(', ')} and ${items[items.length - 1]}`;

export const recommendationFor = (
  firstName: string,
  gaps: readonly string[],
  programme: ProgrammeSummary | undefined,
) => {
  if (gaps.length === 0) {
    return `${firstName} meets the standard for this role in every skill tested so far.`;
  }
  const area = gaps.length === 1 ? 'this gap' : 'these gaps';
  if (!programme) {
    return `${firstName} needs to work on ${listOf(gaps)}. There is no programme matched to this role yet.`;
  }
  return `Enrol ${firstName} in ${programme.provider}’s ${programme.name} programme to work on ${listOf(gaps)} and close ${area}.`;
};
