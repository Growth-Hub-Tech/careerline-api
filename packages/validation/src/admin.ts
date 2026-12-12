import { z } from 'zod';
import { LIMITS } from './auth';

// Mirrors the API's admin password rule (app/admin/passwords.py), which has the final say
export const ADMIN_PASSWORD_MIN_LENGTH = 12;

export const adminSignInSchema = z.object({
  email: z.string().trim().min(1, 'Enter your email').pipe(z.email('Enter a valid email')),
  password: z.string().min(1, 'Enter your password').max(LIMITS.password),
});

export type AdminSignInValues = z.infer<typeof adminSignInSchema>;

export const adminPasswordChangeSchema = z
  .object({
    currentPassword: z.string().min(1, 'Enter your current password').max(LIMITS.password),
    newPassword: z
      .string()
      .min(ADMIN_PASSWORD_MIN_LENGTH, `Use at least ${ADMIN_PASSWORD_MIN_LENGTH} characters`)
      .max(LIMITS.password, `Use ${LIMITS.password} characters or fewer`),
    confirmPassword: z.string().min(1, 'Repeat the new password'),
  })
  .refine((values) => values.newPassword === values.confirmPassword, {
    path: ['confirmPassword'],
    message: 'The passwords don’t match',
  })
  .refine((values) => values.newPassword !== values.currentPassword, {
    path: ['newPassword'],
    message: 'Choose a password you haven’t used here',
  });

export type AdminPasswordChangeValues = z.infer<typeof adminPasswordChangeSchema>;

// AI settings (/admin/ai/*). The API checks the same rules (app/schemas/admin_ai.py) and has
// the final say; these give the admin the message before the request.
const MODEL = /^[A-Za-z0-9][A-Za-z0-9._:/@-]{0,99}$/;
const PROVIDER_NAME = /^[A-Za-z0-9][A-Za-z0-9 ._-]*$/;

export const aiModelSchema = z
  .string()
  .trim()
  .max(100, 'Use 100 characters or fewer')
  .refine((value) => value === '' || MODEL.test(value), 'Use a model name like gpt-4o-mini');

export const aiProviderSchema = z
  .object({
    name: z
      .string()
      .trim()
      .min(1, 'Name the provider')
      .max(80, 'Use 80 characters or fewer')
      .regex(PROVIDER_NAME, 'Use letters, digits, spaces, dots, dashes or underscores'),
    kind: z.enum(['openai', 'compatible']),
    baseUrl: z.string().trim(),
    apiKey: z.string().trim().min(8, 'Paste the provider’s API key').max(500),
    jsonSchema: z.boolean(),
    streaming: z.boolean(),
    embeddings: z.boolean(),
  })
  .refine(
    (values) => values.kind === 'openai' || /^https:\/\/[^\s/]+\.[^\s]+$/.test(values.baseUrl),
    { path: ['baseUrl'], message: 'Enter the provider’s https address' },
  );

export type AiProviderValues = z.infer<typeof aiProviderSchema>;

export const aiBudgetSchema = z
  .object({
    scope: z.enum(['platform', 'organisation', 'user', 'task']),
    scopeRef: z.string().trim().max(60),
    period: z.enum(['day', 'month']),
    limitUsd: z.string().trim(),
    limitTokens: z.string().trim(),
    alertPercents: z.string().trim(),
    hardStop: z.boolean(),
  })
  .refine((values) => values.limitUsd !== '' || values.limitTokens !== '', {
    path: ['limitUsd'],
    message: 'Set a dollar limit, a token limit or both',
  })
  .refine((values) => values.limitUsd === '' || /^\d+(\.\d{1,4})?$/.test(values.limitUsd), {
    path: ['limitUsd'],
    message: 'Enter dollars, like 25 or 12.50',
  })
  .refine((values) => values.limitTokens === '' || /^[1-9]\d*$/.test(values.limitTokens), {
    path: ['limitTokens'],
    message: 'Enter a whole number of tokens',
  })
  .refine((values) => values.scope === 'platform' || values.scopeRef !== '', {
    path: ['scopeRef'],
    message: 'Name the organisation id, learner id or task',
  })
  .refine(
    (values) =>
      !['organisation', 'user'].includes(values.scope) || /^[1-9]\d*$/.test(values.scopeRef),
    { path: ['scopeRef'], message: 'Enter the id as a number' },
  )
  .refine((values) => /^(\d{1,4})(\s*,\s*\d{1,4})*$|^$/.test(values.alertPercents), {
    path: ['alertPercents'],
    message: 'List percentages separated by commas, like 50, 80, 100',
  });

export type AiBudgetValues = z.infer<typeof aiBudgetSchema>;

// The question bank (mirrors the API's BankFillRequest and BankQuestionUpdate)
export const BANK_LEVELS = ['BEGINNER', 'JUNIOR', 'MID', 'ADVANCED'] as const;

export const bankFillSchema = z.object({
  count: z.coerce
    .number({ error: 'Enter how many questions to write' })
    .int('Enter a whole number')
    .min(1, 'Write at least 1 question')
    .max(40, 'Write at most 40 questions at a time'),
  formats: z.array(z.string()).min(1, 'Choose at least one format'),
  levels: z.array(z.enum(BANK_LEVELS)).min(1, 'Choose at least one level'),
  instructions: z.string().trim().max(1000, 'Keep the instructions under 1000 characters'),
});

export type BankFillValues = z.infer<typeof bankFillSchema>;

export const bankEditSchema = z
  .object({
    prompt: z
      .string()
      .trim()
      .min(5, 'Write the question (5 characters or more)')
      .max(4000, 'Keep the question under 4000 characters'),
    explanation: z.string().trim().max(2000, 'Keep the explanation under 2000 characters'),
    options: z.array(z.string().trim().min(1, 'Every option needs text').max(500)),
    correct: z.array(z.number().int().min(0)),
    accepted: z.array(z.string().trim().max(200)),
  })
  .refine((values) => values.options.length === 0 || values.correct.length > 0, {
    path: ['correct'],
    message: 'Mark the right answer',
  });

export type BankEditValues = z.infer<typeof bankEditSchema>;
