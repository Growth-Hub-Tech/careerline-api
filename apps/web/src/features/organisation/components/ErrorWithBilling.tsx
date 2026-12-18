import { Link } from 'react-router-dom';
import { Alert } from '@careerline/ui/Alert';
import { LINK_CLASS } from '@careerline/ui/Button';
import { ApiError, describeError } from '@careerline/shared';
import { useOrganisationCan } from '../lib/permissions';

// An error alert that, for "buy credits" or "needs a plan" (402), links to the billing page when
// the member may open it, and otherwise says who can
export const ErrorWithBilling = ({ error }: { error: unknown }) => {
  const canSeeBilling = useOrganisationCan('organisation.billing.read');
  const needsPayment = error instanceof ApiError && error.status === 402;
  return (
    <Alert variant="error">
      {describeError(error)}
      {needsPayment &&
        (canSeeBilling ? (
          <>
            {' '}
            <Link to="/organisation/billing" className={LINK_CLASS}>
              Go to billing
            </Link>
          </>
        ) : (
          ' Ask an owner or admin of your organisation.'
        ))}
    </Alert>
  );
};
