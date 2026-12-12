import {
  adminPasswordChangeSchema,
  adminSignInSchema,
  aiBudgetSchema,
  aiModelSchema,
  aiProviderSchema,
  bankEditSchema,
  bankFillSchema,
} from './admin';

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

const provider = (overrides: Record<string, unknown> = {}) =>
  aiProviderSchema.safeParse({
    name: 'Main OpenAI',
    kind: 'openai',
    baseUrl: '',
    apiKey: 'sk-test-1234567', // gitleaks:allow (a fake key for the test)
    jsonSchema: true,
    streaming: true,
    embeddings: true,
    ...overrides,
  });

describe('aiProviderSchema', () => {
  it('needs a name and a key; a compatible provider needs an https address', () => {
    expect(provider().success).toBe(true);
    expect(provider({ apiKey: 'short' }).success).toBe(false);
    expect(provider({ name: '!bad' }).success).toBe(false);
    expect(provider({ kind: 'compatible' }).success).toBe(false);
    expect(provider({ kind: 'compatible', baseUrl: 'http://llm.example.com' }).success).toBe(false);
    expect(provider({ kind: 'compatible', baseUrl: 'https://llm.example.com/v1' }).success).toBe(
      true,
    );
  });
});

describe('aiModelSchema', () => {
  it('takes a model name or nothing', () => {
    expect(aiModelSchema.safeParse('gpt-4o-mini').success).toBe(true);
    expect(aiModelSchema.safeParse('').success).toBe(true);
    expect(aiModelSchema.safeParse('gpt 4o').success).toBe(false);
  });
});

const budget = (overrides: Record<string, unknown> = {}) =>
  aiBudgetSchema.safeParse({
    scope: 'platform',
    scopeRef: '',
    period: 'month',
    limitUsd: '100',
    limitTokens: '',
    alertPercents: '50, 80, 100',
    hardStop: true,
    ...overrides,
  });

describe('aiBudgetSchema', () => {
  it('needs a limit, and an id for an organisation or learner', () => {
    expect(budget().success).toBe(true);
    expect(budget({ limitUsd: '' }).success).toBe(false);
    expect(budget({ limitUsd: '', limitTokens: '5000' }).success).toBe(true);
    expect(budget({ limitUsd: 'ten' }).success).toBe(false);
    expect(budget({ scope: 'organisation' }).success).toBe(false);
    expect(budget({ scope: 'organisation', scopeRef: '12' }).success).toBe(true);
    expect(budget({ scope: 'user', scopeRef: 'abc' }).success).toBe(false);
    expect(budget({ alertPercents: '50; 80' }).success).toBe(false);
  });
});

describe('bankFillSchema', () => {
  const fill = (overrides: Record<string, unknown> = {}) =>
    bankFillSchema.safeParse({
      count: '10',
      formats: ['single_choice'],
      levels: ['MID'],
      instructions: '',
      ...overrides,
    });

  it('takes 1 to 40 questions in at least one format and level', () => {
    expect(fill().data?.count).toBe(10);
    expect(fill({ count: '41' }).success).toBe(false);
    expect(fill({ count: '2.5' }).success).toBe(false);
    expect(fill({ formats: [] }).success).toBe(false);
    expect(fill({ levels: ['EXPERT'] }).success).toBe(false);
  });
});

describe('bankEditSchema', () => {
  const edit = (overrides: Record<string, unknown> = {}) =>
    bankEditSchema.safeParse({
      prompt: 'Which join keeps every left row?',
      explanation: '',
      options: ['LEFT', 'INNER', 'CROSS'],
      correct: [0],
      accepted: [],
      ...overrides,
    });

  it('needs a question and, with options, a right answer', () => {
    expect(edit().success).toBe(true);
    expect(edit({ prompt: 'Hm?' }).success).toBe(false);
    expect(edit({ correct: [] }).error?.issues[0]?.message).toBe('Mark the right answer');
    expect(edit({ options: ['LEFT', ' '] }).success).toBe(false);
    expect(edit({ options: [], correct: [] }).success).toBe(true);
  });
});
