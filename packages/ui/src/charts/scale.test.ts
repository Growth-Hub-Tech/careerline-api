import { niceTicks, tickFormatter } from './scale';

describe('niceTicks', () => {
  it('rounds up to clean steps from zero', () => {
    expect(niceTicks(87)).toEqual([0, 20, 40, 60, 80, 100]);
    expect(niceTicks(1)).toEqual([0, 0.2, 0.4, 0.6, 0.8, 1]);
    expect(niceTicks(0)).toEqual([0, 1]);
    expect(niceTicks(0.37)).toEqual([0, 0.1, 0.2, 0.3, 0.4]);
  });
});

describe('tickFormatter', () => {
  it('writes ticks in full below 10,000 and compact above', () => {
    expect(tickFormatter(8000)(2000)).toBe('2,000');
    expect(tickFormatter(40_000)(20_000)).toBe('20K');
  });
});
