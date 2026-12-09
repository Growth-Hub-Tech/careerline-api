import * as z from 'zod';

// Recruiters: send a test to a candidate (a new email becomes a candidate first)
export const assignTestSchema = z.object({
  fullName: z.string().trim().min(1, 'Enter the candidate’s name'),
  email: z.string().trim().email('Enter a valid email address'),
  testId: z.string().min(1, 'Pick the test to send'),
  expiresInDays: z.string(),
});

export type AssignTestValues = z.infer<typeof assignTestSchema>;
