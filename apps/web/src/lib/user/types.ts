export const USER_TYPES = ['beginner', 'self-test', 'recruiter', 'organization'] as const;

export type UserType = (typeof USER_TYPES)[number];

export const USER_TYPE_LABELS: Record<UserType, string> = {
  beginner: 'Beginner',
  'self-test': 'Professional',
  recruiter: 'Recruiter',
  organization: 'Organization',
};

export const isUserType = (value: unknown): value is UserType =>
  USER_TYPES.some((userType) => userType === value);

// An individual account chooses one of these on Get started. The other two belong to organisation
// members, whose role decides their type (an individual can't pick them).
export const INDIVIDUAL_USER_TYPES: readonly UserType[] = ['beginner', 'self-test'];
export const ORGANISATION_USER_TYPES: readonly UserType[] = ['recruiter', 'organization'];

export const isIndividualType = (value: UserType | undefined): value is UserType =>
  value !== undefined && INDIVIDUAL_USER_TYPES.includes(value);

// Who is signed in. The API's HttpOnly cookie is the session itself; the browser only keeps this.
export interface User {
  readonly name: string;
  readonly email: string;
  readonly userType: UserType;
}
