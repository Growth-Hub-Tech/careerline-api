// The heatmap's colour key: a score from 0 to 100 falls in one of four bands
export type ScoreBand = 'excellent' | 'good' | 'average' | 'below';

export const SCORE_BANDS: readonly { band: ScoreBand; label: string; range: string }[] = [
  { band: 'excellent', label: 'Excellent', range: '85% – 100%' },
  { band: 'good', label: 'Good', range: '70% – 84%' },
  { band: 'average', label: 'Average', range: '50% – 69%' },
  { band: 'below', label: 'Below average', range: 'Below 50%' },
];

export const scoreBand = (score: number): ScoreBand => {
  const rounded = Math.round(score);
  if (rounded >= 85) return 'excellent';
  if (rounded >= 70) return 'good';
  if (rounded >= 50) return 'average';
  return 'below';
};
