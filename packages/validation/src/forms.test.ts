import { accountDetailsSchema, assignTestSchema, changePasswordSchema } from './index';

const messagesOf = (result: { error?: { issues: { message: string }[] } }) =>
  result.error?.issues.map((issue) => issue.message) ?? [];

describe('accountDetailsSchema', () => {
  it('needs a name, and the phone may be empty', () => {
    expect(accountDetailsSchema.safeParse({ fullName: 'Ada', phone: '' }).success).toBe(true);
    expect(messagesOf(accountDetailsSchema.safeParse({ fullName: ' ', phone: '' }))).toEqual([
      'Enter your name',
    ]);
  });
});

describe('changePasswordSchema', () => {
  it('needs the current password and a matching new one', () => {
    const ok = { current: 'old-pass', next: 'new-password', repeat: 'new-password' };
    expect(changePasswordSchema.safeParse(ok).success).toBe(true);
    expect(messagesOf(changePasswordSchema.safeParse({ ...ok, repeat: 'other' }))).toEqual([
      'The passwords do not match',
    ]);
    expect(messagesOf(changePasswordSchema.safeParse({ ...ok, current: '' }))).toEqual([
      'Enter your current password',
    ]);
  });
});

describe('assignTestSchema', () => {
  it('needs a name, a valid email and a test', () => {
    const ok = { fullName: 'Ada', email: 'ada@example.com', testId: '201', expiresInDays: '7' };
    expect(assignTestSchema.safeParse(ok).success).toBe(true);
    expect(messagesOf(assignTestSchema.safeParse({ ...ok, email: 'nope', testId: '' }))).toEqual([
      'Enter a valid email address',
      'Pick the test to send',
    ]);
  });
});
