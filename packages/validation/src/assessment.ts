import * as z from 'zod';

// Organisation assessments: the builder's form, one question, and a list of people to invite.
// The API checks the same rules (app/schemas/org_assessments.py); these give early messages.

// The question formats an organisation can use; the first three are answered by choosing options
export const ASSESSMENT_QUESTION_FORMATS = [
  'single_choice',
  'multiple_choice',
  'true_false',
  'short_text',
  'long_text',
  'scenario',
  'structured',
  'code',
] as const;

export type AssessmentQuestionFormatKey = (typeof ASSESSMENT_QUESTION_FORMATS)[number];

export const isChoiceFormat = (format: AssessmentQuestionFormatKey) =>
  format === 'single_choice' || format === 'multiple_choice' || format === 'true_false';

// Graded by AI against a rubric (the AI judges each criterion; the rubric gives the points)
export const isRubricFormat = (format: AssessmentQuestionFormatKey) =>
  format === 'long_text' || format === 'scenario' || format === 'structured' || format === 'code';

/** Lines of a textarea, trimmed, without blank ones. */
export const linesOf = (text: string) =>
  text
    .split(/\r?\n/)
    .map((line) => line.trim())
    .filter(Boolean);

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
      .array(z.enum(ASSESSMENT_QUESTION_FORMATS))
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
    allowPublicSharing: z.boolean(),
    // monitoring: evidence for review, never proof (the API keeps consent always required)
    cameraCheck: z.enum(['off', 'required']),
    fullscreen: z.enum(['off', 'required']),
    trackVisibility: z.boolean(),
    trackClipboard: z.boolean(),
    warnFrom: whole('the first warning', 1, 50),
    flagAfter: whole('the events before action', 1, 100),
    thresholdAction: z.enum(['none', 'flag_for_review', 'disqualify']),
  })
  .refine((v) => v.easy + v.medium + v.hard === 100, {
    path: ['hard'],
    message: 'Easy, medium and hard must add up to 100%',
  })
  .refine((v) => !v.availableFrom || !v.availableUntil || v.availableUntil > v.availableFrom, {
    path: ['availableUntil'],
    message: 'The end must be after the start',
  })
  .refine((v) => v.flagAfter >= v.warnFrom, {
    path: ['flagAfter'],
    message: 'Take action at or after the first warning',
  });

export type AssessmentFormValues = z.input<typeof assessmentFormSchema>;
export type AssessmentFormData = z.output<typeof assessmentFormSchema>;

const criterionSchema = z.object({
  description: z
    .string()
    .trim()
    .min(5, 'Describe the criterion in at least 5 characters')
    .max(500, 'Use 500 characters or fewer'),
  points: z
    .number({ message: 'Give the points' })
    .positive('Give more than 0 points')
    .max(100, 'Give at most 100 points'),
});

export const assessmentQuestionSchema = z
  .object({
    skillId: z.number({ message: 'Choose the skill' }),
    format: z.enum(ASSESSMENT_QUESTION_FORMATS),
    difficulty: z.enum(['easy', 'medium', 'hard']),
    prompt: z
      .string()
      .trim()
      .min(1, 'Write the question')
      .max(2000, 'Use 2000 characters or fewer'),
    // choice formats
    options: z.array(z.string().trim().max(500, 'Use 500 characters or fewer')).max(6),
    correct: z.array(z.number()),
    // short_text: every accepted answer, one per line
    accepted: z.string().default(''),
    // long_text, scenario, structured, code
    rubric: z.array(criterionSchema).max(12, 'Use at most 12 criteria').default([]),
    // structured: the fields to fill in, one label per line
    fields: z.string().default(''),
    // code
    language: z.string().trim().max(40, 'Use 40 characters or fewer').default(''),
  })
  .superRefine((q, ctx) => {
    const issue = (path: string, message: string) =>
      ctx.addIssue({ code: 'custom', path: [path], message });
    if (isChoiceFormat(q.format)) {
      if (q.options.length < 2) issue('options', 'Give at least 2 options');
      if (q.options.some((option) => !option)) issue('options', 'Fill in every option');
      if (new Set(q.options.map((o) => o.toLowerCase())).size !== q.options.length)
        issue('options', 'Options must differ');
      if (q.correct.length === 0) issue('correct', 'Mark the correct answer');
      else if (q.format !== 'multiple_choice' && q.correct.length !== 1)
        issue('correct', 'Mark exactly one correct answer');
      else if (q.format === 'multiple_choice' && q.correct.length >= q.options.length)
        issue('correct', 'Leave at least one wrong option');
      return;
    }
    if (q.format === 'short_text') {
      const accepted = linesOf(q.accepted);
      if (accepted.length === 0) issue('accepted', 'Give at least one accepted answer');
      if (accepted.length > 20) issue('accepted', 'Give at most 20 accepted answers');
      if (accepted.some((answer) => answer.length > 200))
        issue('accepted', 'Keep each accepted answer to 200 characters');
      return;
    }
    if (q.rubric.length < 2) issue('rubric', 'Give at least 2 rubric criteria');
    if (q.format === 'structured') {
      const fields = linesOf(q.fields);
      if (fields.length === 0) issue('fields', 'Name at least one field to fill in');
      if (fields.length > 20) issue('fields', 'Name at most 20 fields');
      if (fields.some((label) => label.length > 120))
        issue('fields', 'Keep each field label to 120 characters');
    }
  });

/** A structured field's name, from its label: lowercase letters, digits and underscores. */
export const fieldName = (label: string, index: number) => {
  const name = label
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, '_')
    .replace(/^_+|_+$/g, '')
    .slice(0, 50);
  return /^[a-z]/.test(name) ? name : `field_${index + 1}${name ? `_${name}` : ''}`.slice(0, 60);
};

export type AssessmentQuestionInputValues = z.input<typeof assessmentQuestionSchema>;
export type AssessmentQuestionValues = z.output<typeof assessmentQuestionSchema>;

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
