import type { Account } from '@careerline/shared';
import { isIndividualType, type User, type UserType } from './types';

type OrganisationRole = NonNullable<Account['organisation_role']>;

const TYPE_FOR_ROLE: Readonly<Record<OrganisationRole, UserType>> = {
  owner: 'organization',
  admin: 'organization',
  recruiter: 'recruiter',
  // Sees the organisation's screens; the API refuses every change (read permissions only)
  viewer: 'organization',
};

// The account's organisation role decides the user type on any device. For an account outside any
// organisation only an individual type chosen on Get started (kept in this browser) counts: a
// recruiter or organization choice from before organisation accounts existed is no choice.
export const userTypeFor = (
  organisationRole: Account['organisation_role'] | undefined,
  chosen: UserType | undefined,
): UserType | undefined =>
  organisationRole
    ? TYPE_FOR_ROLE[organisationRole]
    : isIndividualType(chosen)
      ? chosen
      : undefined;

// Get started is for someone outside any organisation who has not chosen an individual type here
export const needsUserType = (user: User, chosen: UserType | undefined) =>
  !isIndividualType(chosen) && isIndividualType(user.userType);

// Whether the account's organisation role allows something (organisation.users.manage, ...). The
// API sends the list with the account, so the role rules live only in the API.
export const accountCan = (account: Pick<Account, 'permissions'>, permission: string) =>
  account.permissions?.includes(permission) ?? false;
