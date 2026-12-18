import type { LearningPathSummary } from '@careerline/shared';

export const STATUS_LABELS: Record<LearningPathSummary['status'], string> = {
  active: 'In progress',
  completed: 'Completed',
  superseded: 'Replaced by a newer path',
};
