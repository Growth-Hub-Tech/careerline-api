import { useUserStore } from '../user/store';

// Unfinished questionnaire answers, kept on this device so the person can stop and come back.
// They are removed once the answers are sent.
export interface IntakeProgress {
  readonly version: string;
  readonly index: number;
  readonly answers: Readonly<Record<string, readonly string[]>>;
}

const keyFor = () => `careerline.intake.${useUserStore.getState().user?.email ?? 'guest'}`;

const isAnswers = (value: unknown): value is Record<string, string[]> =>
  typeof value === 'object' &&
  value !== null &&
  Object.values(value).every(
    (item) => Array.isArray(item) && item.every((entry) => typeof entry === 'string'),
  );

const isProgress = (value: unknown): value is IntakeProgress => {
  if (typeof value !== 'object' || value === null) return false;
  const { version, index, answers } = value as Record<string, unknown>;
  return (
    typeof version === 'string' &&
    typeof index === 'number' &&
    Number.isInteger(index) &&
    index >= 0 &&
    isAnswers(answers)
  );
};

export const readIntakeProgress = (): IntakeProgress | null => {
  try {
    const raw = window.localStorage.getItem(keyFor());
    const parsed: unknown = raw ? JSON.parse(raw) : null;
    return isProgress(parsed) ? parsed : null;
  } catch {
    return null;
  }
};

export const saveIntakeProgress = (progress: IntakeProgress) => {
  try {
    window.localStorage.setItem(keyFor(), JSON.stringify(progress));
  } catch {
    return;
  }
};

export const clearIntakeProgress = () => {
  try {
    window.localStorage.removeItem(keyFor());
  } catch {
    return;
  }
};
