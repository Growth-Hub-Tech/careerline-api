import { Link, useNavigate } from 'react-router-dom';
import { LINK_CLASS } from '@careerline/ui/Button';
import { useCreateAssessment } from '../api/assessments';
import { AssessmentForm } from '../components/assessments/AssessmentForm';
import { formFromSettings, settingsFromForm } from '../lib/assessments';

// A new assessment starts as draft version 1; its page then generates and reviews the questions
export const AssessmentNew = () => {
  const navigate = useNavigate();
  const create = useCreateAssessment();

  return (
    <div className="flex w-full max-w-[1000px] flex-col gap-8 px-5 py-10 sm:px-20">
      <Link to="/assessments" className={`w-fit text-[14px] ${LINK_CLASS}`}>
        Back to assessments
      </Link>
      <h1 className="page-title">New assessment</h1>
      <AssessmentForm
        defaultValues={formFromSettings('', null)}
        submitLabel="Create draft"
        onSubmit={async (values) => {
          const created = await create.mutateAsync({
            name: values.name,
            description: values.description || null,
            settings: settingsFromForm(values),
          });
          navigate(`/assessments/${created.assessment_id}`);
        }}
      />
    </div>
  );
};
