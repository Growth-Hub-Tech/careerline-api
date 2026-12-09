import { adminPasswordChangeSchema, adminSignInSchema } from './admin';

const change = (overrides: Record<string, string> = {}) =>
  adminPasswordChangeSchema.safeParse({
    currentPassword: 'temporary-pass',
    newPassword: 'a long and unusual phrase',
    confirmPassword: 'a long and unusual phrase',
    ...overrides,
  });

describe('adminSignInSchema', () => {
  it('needs an email and a password', () => {
    expect(adminSignInSchema.safeParse({ email: ' ops@example.com ', password: 'x' }).data).toEqual(
      { email: 'ops@example.com', password: 'x' },
    );
    expect(adminSignInSchema.safeParse({ email: 'not-an-email', password: 'x' }).success).toBe(
      false,
    );
    expect(adminSignInSchema.safeParse({ email: 'ops@example.com', password: '' }).success).toBe(
      false,
    );
  });
});

describe('adminPasswordChangeSchema', () => {
  it('accepts a long new password typed twice', () => {
    expect(change().success).toBe(true);
  });

  it.each([
    [{ newPassword: 'short', confirmPassword: 'short' }, 'newPassword'],
    [{ confirmPassword: 'something else entirely' }, 'confirmPassword'],
    [
      {
        newPassword: 'temporary-pass-x',
        confirmPassword: 'temporary-pass-x',
        currentPassword: 'temporary-pass-x',
      },
      'newPassword',
    ],
  ])('refuses %o', (overrides, field) => {
    const result = change(overrides);
    expect(result.success).toBe(false);
    expect(result.error?.issues.map((issue) => issue.path[0])).toContain(field);
  });
});
