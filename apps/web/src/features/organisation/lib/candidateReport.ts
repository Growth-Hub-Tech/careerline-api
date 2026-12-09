import type { Status } from '@careerline/ui/StatusLabel';
import type { CandidateReport, CandidateTestResult } from '../../../lib/api';

export const overallScore = (results: readonly CandidateTestResult[]) => {
  const shared = results.filter((result) => result.shared);
  if (shared.length === 0) return null;
  return shared.reduce((sum, result) => sum + result.percentage_score, 0) / shared.length;
};

// The hiring verdict, as the candidate report states it
export const FIT: Record<
  CandidateReport['fit'],
  { readonly label: string; readonly tone: Status }
> = {
  strong_fit: { label: 'Strong fit', tone: 'success' },
  possible_fit: { label: 'Possible fit', tone: 'warning' },
  not_a_fit: { label: 'Not a fit', tone: 'error' },
};
