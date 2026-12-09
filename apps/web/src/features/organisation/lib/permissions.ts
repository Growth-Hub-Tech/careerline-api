import { useAccount } from '../../../lib/api/queries';
import { accountCan } from '../../../lib/user';

// Whether the signed-in member's role allows an action (organisation.team.manage, ...), so a
// screen offers only what the API will accept. Until the account loads, it offers nothing.
export const useOrganisationCan = (permission: string) => {
  const { data: account } = useAccount();
  return account ? accountCan(account, permission) : false;
};
