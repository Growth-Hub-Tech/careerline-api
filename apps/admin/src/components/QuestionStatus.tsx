import { Badge } from '@careerline/ui/Badge';

export const QuestionStatus = ({ status }: { status: string }) => {
  if (status === 'ACTIVE') return <Badge status="success">Active</Badge>;
  if (status === 'DRAFT') return <Badge status="neutral">Draft</Badge>;
  if (status === 'NEEDS_REVIEW') return <Badge status="error">Needs review</Badge>;
  return <Badge status="neutral">Retired</Badge>;
};
