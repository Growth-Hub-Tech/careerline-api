// The sign-up in progress (Sign up -> Complete profile), kept for this tab only
const KEY = 'careerline.pending-email';
const DETAILS_KEY = 'careerline.pending-sign-up';

export type AccountType = 'individual' | 'organisation';

export interface PendingSignUp {
  readonly accountType: AccountType;
  readonly referralCode?: string;
  /** Signing up from an invitation link: the API checks the email is the invited one */
  readonly invitationToken?: string;
}

const write = (key: string, value: string) => {
  try {
    window.sessionStorage.setItem(key, value);
  } catch {
    return;
  }
};

export const rememberPendingEmail = (email: string, details?: PendingSignUp) => {
  write(KEY, email);
  if (details) write(DETAILS_KEY, JSON.stringify(details));
};

export const readPendingEmail = (): string | undefined => {
  try {
    return window.sessionStorage.getItem(KEY) ?? undefined;
  } catch {
    return undefined;
  }
};

export const readPendingSignUp = (): PendingSignUp => {
  try {
    const stored: unknown = JSON.parse(window.sessionStorage.getItem(DETAILS_KEY) ?? 'null');
    if (stored && typeof stored === 'object' && 'accountType' in stored) {
      const { accountType, referralCode, invitationToken } = stored as Record<string, unknown>;
      return {
        accountType: accountType === 'organisation' ? 'organisation' : 'individual',
        referralCode: typeof referralCode === 'string' ? referralCode : undefined,
        invitationToken: typeof invitationToken === 'string' ? invitationToken : undefined,
      };
    }
  } catch {
    // An unreadable value is treated as none
  }
  return { accountType: 'individual' };
};

export const forgetPendingEmail = () => {
  try {
    window.sessionStorage.removeItem(KEY);
    window.sessionStorage.removeItem(DETAILS_KEY);
  } catch {
    return;
  }
};
