import { useQuery } from '@tanstack/react-query';
import { Button } from '@careerline/ui/Button';
import { Dialog } from '@careerline/ui/Dialog';
import { QueryState } from '@careerline/ui/PageState';
import { CandidateQuestion } from '../../../assessments';
import { assessmentQueries } from '../../api/assessments';

interface PreviewDialogProps {
  readonly assessmentId: number;
  readonly versionId: number;
  readonly onClose: () => void;
}

// The version exactly as candidates get it from the API: no answer key, rubric or explanation
export const PreviewDialog = ({ assessmentId, versionId, onClose }: PreviewDialogProps) => {
  const query = useQuery(assessmentQueries.preview(assessmentId, versionId));

  return (
    <Dialog
      open
      onClose={onClose}
      title="Preview as a candidate"
      footer={
        <div className="flex justify-end">
          <Button variant="secondary" onClick={onClose}>
            Close
          </Button>
        </div>
      }
    >
      <QueryState query={query} loadingTitle="Loading the preview">
        {(preview) => (
          <div className="flex flex-col gap-5">
            <p className="text-[14px] text-slate-600">
              {preview.assessment_name} · {preview.questions.length} questions ·{' '}
              {preview.time_limit_minutes} minutes. Candidates see no answers, rubric or
              explanations.
            </p>
            <ol className="flex flex-col gap-4">
              {preview.questions.map((question) => (
                <li key={question.question_id} className="rounded-xl border border-slate-200 p-5">
                  <CandidateQuestion question={question} />
                </li>
              ))}
            </ol>
          </div>
        )}
      </QueryState>
    </Dialog>
  );
};
