import { scoreBand } from './scoreBand';

describe('scoreBand', () => {
  it.each([
    [100, 'excellent'],
    [85, 'excellent'],
    [84.6, 'excellent'],
    [84, 'good'],
    [70, 'good'],
    [69, 'average'],
    [50, 'average'],
    [49, 'below'],
    [0, 'below'],
  ] as const)('puts %s in %s', (score, band) => {
    expect(scoreBand(score)).toBe(band);
  });
});
