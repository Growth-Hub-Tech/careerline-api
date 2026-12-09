import { Button, SECONDARY_ACTION } from '@careerline/ui/Button';
import { ErrorPage } from '@careerline/ui/ErrorPage';

interface ErrorScreenProps {
  readonly onRetry?: () => void;
}

export const ErrorScreen = ({ onRetry }: ErrorScreenProps) => (
  <ErrorPage
    fullScreen
    code="500"
    title="Something went wrong"
    description="An unexpected error stopped this page from loading. Try again, or head back to the homepage."
  >
    {onRetry && (
      <Button fullWidth={false} onClick={onRetry}>
        Try again
      </Button>
    )}
    <a href="/" className={SECONDARY_ACTION}>
      Go to homepage
    </a>
  </ErrorPage>
);
