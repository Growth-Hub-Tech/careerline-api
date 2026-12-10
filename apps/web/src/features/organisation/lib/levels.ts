import type { LevelName } from '../../../lib/api';
import { LEVEL_LABELS } from '../../../lib/tests/catalog';

export const LEVEL_ORDER: readonly LevelName[] = ['BEGINNER', 'JUNIOR', 'MID', 'ADVANCED'];

export const compareToStandard = (current: LevelName | null, standard: LevelName) => {
  const label = LEVEL_LABELS[standard];
  if (!current) return `${label}: not measured yet`;

  const gap = LEVEL_ORDER.indexOf(standard) - LEVEL_ORDER.indexOf(current);
  if (gap <= 0) return `${label}: meets it`;
  return `${label}: ${gap} ${gap === 1 ? 'level' : 'levels'} below`;
};

// A role skill's level is set for the mid title; another title moves it by as many steps as that
// title's expected level is from MID, staying between BEGINNER and ADVANCED (GET /job-titles)
export const levelForTitle = (midLevel: LevelName, titleLevel: LevelName): LevelName => {
  const shift = LEVEL_ORDER.indexOf(titleLevel) - LEVEL_ORDER.indexOf('MID');
  const index = LEVEL_ORDER.indexOf(midLevel) + shift;
  return LEVEL_ORDER[Math.min(Math.max(index, 0), LEVEL_ORDER.length - 1)];
};
