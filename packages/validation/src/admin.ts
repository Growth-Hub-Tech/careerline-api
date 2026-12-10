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
