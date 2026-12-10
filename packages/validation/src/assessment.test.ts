import { assessmentFormSchema, assessmentQuestionSchema, parseInvitees } from './assessment';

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
