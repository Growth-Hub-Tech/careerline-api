import { describe, expect, it } from 'vitest';
import { MAX_COMPARED, compareIds, skillLine } from './assessments';

const skill = {
  skill_id: 1,
  skill_name: 'SQL',
  correct: 2,
  total: 5,
  percentage: 40.4,
  demonstrated_level: 'BEGINNER',
  claimed_level: null,
} as const;

describe('compareIds', () => {
  it('keeps distinct positive ids in the order given', () => {
    expect(compareIds('4,2,4,x,-1,0,2.5')).toEqual([4, 2]);
  });

  it('stops at the most the API compares', () => {
    expect(compareIds('1,2,3,4,5,6')).toHaveLength(MAX_COMPARED);
  });

  it('reads a missing parameter as none', () => {
    expect(compareIds(null)).toEqual([]);
  });
});

describe('skillLine', () => {
  it('shows the measured level, and the claim only when one was made', () => {
    expect(skillLine(skill)).toBe('40% · shown Beginner');
    expect(skillLine({ ...skill, claimed_level: 'MID' })).toBe(
      '40% · shown Beginner · claimed Mid',
    );
  });
});
