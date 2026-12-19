import { apiGet, apiPost, API_ROUTES } from '../api';
import { ApiError } from '@careerline/shared';
import { SESSION_COOKIE_BLOCKED } from '@careerline/shared';
import type {
  Account,
  OrganisationProfile,
  RegisterRequest,
  TokenResponse,
} from '@careerline/shared';

interface Credentials {
  readonly email: string;
  readonly password: string;
}

export interface Registration extends Credentials {
  readonly fullName: string;
  readonly phone: string;
  /** An organisation account: the organisation is created with this account as its owner */
  readonly organisation?: OrganisationProfile;
  readonly referralCode?: string;
  readonly invitationToken?: string;
}

// The account says who this is on any device (its organisation role). It is read right after
// signing in, with the session cookie the sign-in has just set: a 401 here means the browser
// refused the cookie.
const accountAfterSignIn = async () => {
  try {
    return await apiGet<Account>(API_ROUTES.accounts.me);
  } catch (error) {
    if (error instanceof ApiError && error.status === 401) {
      throw new ApiError({
        status: 401,
        code: SESSION_COOKIE_BLOCKED,
        message:
          'Your browser did not keep you signed in. Allow cookies for this site and try again.',
      });
    }
    throw error;
  }
};

export const signInWithPassword = async ({ email, password }: Credentials): Promise<Account> => {
  await apiPost<TokenResponse>(
    API_ROUTES.auth.login,
    new URLSearchParams({ username: email, password }),
    { auth: false },
  );
  return accountAfterSignIn();
};

// Signing up also signs in: the answer sets the session cookie
export const registerAccount = async ({
  email,
  fullName,
  phone,
  password,
  organisation,
  referralCode,
  invitationToken,
}: Registration): Promise<Account> => {
  const details: RegisterRequest = {
    full_name: fullName,
    email,
    phone,
    password,
    account_type: organisation ? 'organisation' : 'individual',
    ...(organisation ? { organisation } : {}),
    ...(referralCode ? { referral_code: referralCode } : {}),
    ...(invitationToken ? { invitation_token: invitationToken } : {}),
  };
  await apiPost<unknown>(API_ROUTES.auth.register, details, { auth: false });
  return accountAfterSignIn();
};

export const signOutOfApi = (everywhere = false) =>
  apiPost<unknown>(API_ROUTES.auth.logout, undefined, { query: { everywhere } });
