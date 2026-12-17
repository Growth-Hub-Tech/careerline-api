import {
  assessmentFormSchema,
  assessmentQuestionSchema,
  fieldName,
  parseInvitees,
} from './assessment';

const form = {
  name: 'Analyst screen',
  description: '',
  skillIds: [1],
  expectedLevel: 'MID' as const,
  assessmentType: 'screening' as const,
  questionFormats: ['single_choice' as const],
  questionCount: '20',
  easy: '30',
  medium: '50',
  hard: '20',
  timeLimitMinutes: '30',
  passingScore: '60',
  instructions: '',
  invitationDeadline: '',
  availableFrom: '',
  availableUntil: '',
  allowPublicSharing: false,
  cameraCheck: 'off',
  fullscreen: 'required',
  trackVisibility: true,
  trackClipboard: true,
  warnFrom: '1',
  flagAfter: '5',
  thresholdAction: 'flag_for_review',
};

describe('the assessment form', () => {
  it('accepts a complete form', () => {
    expect(assessmentFormSchema.safeParse(form).success).toBe(true);
  });

  it('needs the difficulty mix to add up to 100', () => {
    const result = assessmentFormSchema.safeParse({ ...form, hard: '10' });
    expect(result.success).toBe(false);
  });

  it('needs a skill', () => {
    expect(assessmentFormSchema.safeParse({ ...form, skillIds: [] }).success).toBe(false);
  });

  it('takes action only at or after the first warning', () => {
    const result = assessmentFormSchema.safeParse({ ...form, warnFrom: '3', flagAfter: '2' });
    expect(result.error?.issues[0]?.path).toEqual(['flagAfter']);
  });
});

describe('a question', () => {
  const question = {
    skillId: 1,
    format: 'single_choice' as const,
    difficulty: 'easy' as const,
    prompt: 'What is 2 + 2?',
    options: ['3', '4'],
    correct: [1],
  };

  it('accepts one right answer', () => {
    expect(assessmentQuestionSchema.safeParse(question).success).toBe(true);
  });

  it('refuses two right answers on a single choice question', () => {
    expect(assessmentQuestionSchema.safeParse({ ...question, correct: [0, 1] }).success).toBe(
      false,
    );
  });

  it('refuses repeated options', () => {
    expect(assessmentQuestionSchema.safeParse({ ...question, options: ['4', '4'] }).success).toBe(
      false,
    );
  });

  it('takes accepted answers for a short answer, without options', () => {
    const short = { ...question, format: 'short_text' as const, options: [], correct: [] };
    expect(assessmentQuestionSchema.safeParse(short).success).toBe(false);
    expect(assessmentQuestionSchema.safeParse({ ...short, accepted: '4\nfour' }).success).toBe(
      true,
    );
  });

  it('needs a rubric of 2 criteria for a written answer, and fields for a structured one', () => {
    const rubric = [
      { description: 'Explains the idea', points: 2 },
      { description: 'Gives an example', points: 1 },
    ];
    const written = { ...question, format: 'long_text' as const, options: [], correct: [] };
    expect(assessmentQuestionSchema.safeParse(written).success).toBe(false);
    expect(assessmentQuestionSchema.safeParse({ ...written, rubric }).success).toBe(true);
    const structured = { ...written, format: 'structured' as const, rubric };
    expect(assessmentQuestionSchema.safeParse(structured).success).toBe(false);
    expect(
      assessmentQuestionSchema.safeParse({ ...structured, fields: 'Root cause\nFix' }).success,
    ).toBe(true);
  });

  it('turns a field label into a field name', () => {
    expect(fieldName('Root cause', 0)).toBe('root_cause');
    expect(fieldName('2nd step', 1)).toBe('field_2_2nd_step');
  });
});

describe('parseInvitees', () => {
  it('reads email and name in either order and skips a header', () => {
    expect(parseInvitees('email,name\nAda@Example.com, Ada\nBola, bola@example.com\n\n')).toEqual({
      rows: [
        { email: 'ada@example.com', fullName: 'Ada' },
        { email: 'bola@example.com', fullName: 'Bola' },
      ],
      invalid: [],
    });
  });

  it('reports lines without an email', () => {
    expect(parseInvitees('ada@example.com\nno email here').invalid).toEqual([2]);
  });
});
