import { clearIntakeProgress, readIntakeProgress, saveIntakeProgress } from './intakeProgress';

describe('intake progress', () => {
  beforeEach(() => window.localStorage.clear());

  it('keeps unfinished answers so the person can come back', () => {
    saveIntakeProgress({ version: 'v1', index: 2, answers: { q1: ['a'], q2: ['b', 'c'] } });

    expect(readIntakeProgress()).toEqual({
      version: 'v1',
      index: 2,
      answers: { q1: ['a'], q2: ['b', 'c'] },
    });
  });

  it('forgets the answers once they are sent', () => {
    saveIntakeProgress({ version: 'v1', index: 0, answers: {} });
    clearIntakeProgress();

    expect(readIntakeProgress()).toBeNull();
  });

  it('ignores anything that is not saved progress', () => {
    window.localStorage.setItem('careerline.intake.guest', '{"version":"v1","index":-1}');
    expect(readIntakeProgress()).toBeNull();

    window.localStorage.setItem('careerline.intake.guest', 'not json');
    expect(readIntakeProgress()).toBeNull();
  });
});
