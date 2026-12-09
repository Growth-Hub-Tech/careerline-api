import { useNavigate } from 'react-router-dom';
import { AuthText, AuthTitle, CardAuthLayout, DashedLink } from '../components/Auth';
import { Button } from '@careerline/ui/Button';
import { readIntakeProgress } from '../lib/beginner/intakeProgress';

export const AssessmentStart = () => {
  const navigate = useNavigate();
  const hasProgress = readIntakeProgress() !== null;

  return (
    <CardAuthLayout wide>
      <AuthTitle>Start your test</AuthTitle>
      <AuthText className="mt-6">
        Your test is a series of questions about your personality, future goals, time availability
        and financial capacity.
      </AuthText>
      <AuthText className="mt-4">
        You don’t need to finish everything in one go. You can always come back to continue where
        you stopped.
      </AuthText>
      <Button variant="secondary" className="mt-8" onClick={() => navigate('/assessment')}>
        {hasProgress ? 'Continue Test' : 'Start Test'}
      </Button>
      <div className="mt-6 text-center">
        <DashedLink to="/dashboard">Go to my Dashboard</DashedLink>
      </div>
    </CardAuthLayout>
  );
};
