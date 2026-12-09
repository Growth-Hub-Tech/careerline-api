import { apiGet, apiPost } from '../api';
import { ApiError } from '@careerline/shared';
import { SESSION_COOKIE_BLOCKED } from '@careerline/shared';
import { account } from '../../test/fixtures/account';
import { registerAccount, signInWithPassword, signOutOfApi } from './auth';

vi.mock('../api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../api')>()),
  apiGet: vi.fn(),
  apiPost: vi.fn(),
}));

const CREDENTIALS = { email: 'skye@example.com', password: 'secret123' };

beforeEach(() => {
  vi.mocked(apiPost).mockResolvedValue({ access_token: 'x', token_type: 'bearer' });
  vi.mocked(apiGet).mockResolvedValue(account());
});

afterEach(() => vi.clearAllMocks());

describe('signing in', () => {
  it('sends the login form, then reads the account with the new cookie', async () => {
    await expect(signInWithPassword(CREDENTIALS)).resolves.toEqual(account());

    const [path, body, options] = vi.mocked(apiPost).mock.calls[0];
    expect(path).toBe('/auth/login');
    expect(String(body)).toBe('username=skye%40example.com&password=secret123');
    expect(options).toEqual({ auth: false });
    expect(apiGet).toHaveBeenCalledWith('/accounts/me');
  });

  it('says the browser refused the cookie when the account cannot be read', async () => {
    vi.mocked(apiGet).mockRejectedValue(new ApiError({ status: 401, message: 'x' }));

    await expect(signInWithPassword(CREDENTIALS)).rejects.toMatchObject({
      code: SESSION_COOKIE_BLOCKED,
    });
  });

  it('passes any other failure on', async () => {
    const down = new ApiError({ status: 503, message: 'Down' });
    vi.mocked(apiGet).mockRejectedValue(down);

    await expect(signInWithPassword(CREDENTIALS)).rejects.toBe(down);
  });
});

describe('creating an account', () => {
  const REGISTRATION = { ...CREDENTIALS, fullName: 'Skye Favour', phone: '08012345678' };

  it('registers and is signed in by the answer, with no second sign-in', async () => {
    await expect(registerAccount(REGISTRATION)).resolves.toEqual(account());

    expect(apiPost).toHaveBeenCalledTimes(1);
    expect(apiPost).toHaveBeenCalledWith(
      '/auth/register',
      {
        full_name: 'Skye Favour',
        email: 'skye@example.com',
        phone: '08012345678',
        password: 'secret123',
        account_type: 'individual',
      },
      { auth: false },
    );
  });

  it('creates the organisation with the account and passes on a referral code', async () => {
    const organisation = { name: 'Acme Ltd', industry: 'Retail' };
    await registerAccount({ ...REGISTRATION, organisation, referralCode: 'abc123' });

    expect(apiPost).toHaveBeenCalledWith(
      '/auth/register',
      expect.objectContaining({
        account_type: 'organisation',
        organisation,
        referral_code: 'abc123',
      }),
      { auth: false },
    );
  });

  it('says so when the browser refused the session cookie', async () => {
    vi.mocked(apiGet).mockRejectedValue(new ApiError({ status: 401, message: 'Signed out' }));

    await expect(registerAccount(REGISTRATION)).rejects.toMatchObject({
      code: 'session_cookie_blocked',
    });
  });

  it('fails when the account cannot be created', async () => {
    const taken = new ApiError({ status: 409, message: 'Taken' });
    vi.mocked(apiPost).mockRejectedValueOnce(taken);

    await expect(registerAccount(REGISTRATION)).rejects.toBe(taken);
  });
});

describe('signing out', () => {
  it('can end every session', async () => {
    await signOutOfApi(true);

    expect(apiPost).toHaveBeenCalledWith('/auth/logout', undefined, {
      query: { everywhere: true },
    });
  });
});
