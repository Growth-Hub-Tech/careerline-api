import * as z from 'zod';

// Organisation assessments: the builder's form, one question, and a list of people to invite.
// The API checks the same rules (app/schemas/org_assessments.py); these give early messages.

const whole = (label: string, min: number, max: number) =>
  z.coerce
    .number({ message: `Enter ${label}` })
    .int(`Enter ${label} as a whole number`)
    .min(min, `${label[0]?.toUpperCase()}${label.slice(1)} is at least ${min}`)
    .max(max, `${label[0]?.toUpperCase()}${label.slice(1)} is at most ${max}`);

export const assessmentFormSchema = z
  .object({
    name: z.string().trim().min(1, 'Name the assessment').max(160, 'Use 160 characters or fewer'),
    description: z.string().trim().max(2000, 'Use 2000 characters or fewer'),
    skillIds: z
      .array(z.number())
      .min(1, 'Choose at least one skill')
      .max(8, 'Choose up to 8 skills'),
    expectedLevel: z.enum(['BEGINNER', 'JUNIOR', 'MID', 'ADVANCED']),
    assessmentType: z.enum(['screening', 'skills_check', 'certification', 'practice']),
    questionFormats: z
      .array(z.enum(['single_choice', 'multiple_choice', 'true_false']))
      .min(1, 'Choose at least one question format'),
    questionCount: whole('the number of questions', 1, 60),
    easy: whole('the easy share', 0, 100),
    medium: whole('the medium share', 0, 100),
    hard: whole('the hard share', 0, 100),
    timeLimitMinutes: whole('the time limit', 5, 240),
    passingScore: whole('the passing score', 0, 100),
    instructions: z.string().trim().max(2000, 'Use 2000 characters or fewer'),
    invitationDeadline: z.string(),
    availableFrom: z.string(),
    availableUntil: z.string(),
  })
  .refine((v) => v.easy + v.medium + v.hard === 100, {
    path: ['hard'],
    message: 'Easy, medium and hard must add up to 100%',
  })
  .refine((v) => !v.availableFrom || !v.availableUntil || v.availableUntil > v.availableFrom, {
    path: ['availableUntil'],
    message: 'The end must be after the start',
  });

export type AssessmentFormValues = z.input<typeof assessmentFormSchema>;
export type AssessmentFormData = z.output<typeof assessmentFormSchema>;

export const assessmentQuestionSchema = z
  .object({
    skillId: z.number({ message: 'Choose the skill' }),
    format: z.enum(['single_choice', 'multiple_choice', 'true_false']),
    difficulty: z.enum(['easy', 'medium', 'hard']),
    prompt: z
      .string()
      .trim()
      .min(1, 'Write the question')
      .max(2000, 'Use 2000 characters or fewer'),
    options: z
      .array(
        z.string().trim().min(1, 'Fill in every option').max(500, 'Use 500 characters or fewer'),
      )
      .min(2, 'Give at least 2 options')
      .max(6, 'Give at most 6 options'),
    correct: z.array(z.number()).min(1, 'Mark the correct answer'),
  })
  .refine((q) => new Set(q.options.map((o) => o.toLowerCase())).size === q.options.length, {
    path: ['options'],
    message: 'Options must differ',
  })
  .refine((q) => q.format === 'multiple_choice' || q.correct.length === 1, {
    path: ['correct'],
    message: 'Mark exactly one correct answer',
  })
  .refine((q) => q.format !== 'multiple_choice' || q.correct.length < q.options.length, {
    path: ['correct'],
    message: 'Leave at least one wrong option',
  });

export type AssessmentQuestionValues = z.infer<typeof assessmentQuestionSchema>;

const EMAIL = /^[^\s@,;]+@[^\s@,;]+\.[^\s@,;]+$/;

export interface InviteeRow {
  readonly email: string;
  readonly fullName: string;
}

// People to invite, one per line: "email, name" or "name, email" (a CSV's header row and blank
// lines are skipped). Lines without a valid email come back in `invalid` (1 = first line).
export const parseInvitees = (text: string): { rows: InviteeRow[]; invalid: number[] } => {
  const rows: InviteeRow[] = [];
  const invalid: number[] = [];
  text.split(/\r?\n/).forEach((line, index) => {
    const cells = line
      .split(/[,;\t]/)
      .map((cell) => cell.trim().replace(/^"|"$/g, ''))
      .filter(Boolean);
    if (cells.length === 0) return;
    const email = cells.find((cell) => EMAIL.test(cell));
    if (!email) {
      if (index > 0 || !/email/i.test(line)) invalid.push(index + 1);
      return;
    }
    const name = cells.find((cell) => cell !== email) ?? email.split('@')[0] ?? email;
    rows.push({ email: email.toLowerCase(), fullName: name.slice(0, 120) });
  });
  return { rows, invalid };
};
