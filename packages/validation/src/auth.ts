import * as z from 'zod';
import { organisationProfileSchema } from './organisation';

// The longest values the API accepts (the account's database columns, and a password cap)
export const LIMITS = { name: 100, email: 100, phone: 20, password: 128 } as const;

const tooLong = (limit: number) => `Use ${limit} characters or fewer`;

const email = z
  .string()
  .trim()
  .min(1, 'Email is required')
  .max(LIMITS.email, tooLong(LIMITS.email))
  .pipe(z.email('Enter a valid email address'));

export const fullName = z.string().trim().max(LIMITS.name, tooLong(LIMITS.name));
export const phone = z.string().trim().max(LIMITS.phone, tooLong(LIMITS.phone));
export const newPassword = z
  .string()
  .min(8, 'Use at least 8 characters')
  .max(LIMITS.password, tooLong(LIMITS.password));

export const signInSchema = z.object({
  email,
  password: z.string().min(1, 'Password is required'),
});

// Sign up: the email, and whether the account is for one person or an organisation
export const signUpSchema = z.object({
  email,
  accountType: z.enum(['individual', 'organisation']),
});

// Emails are not sent yet, so every account resets its password with this PIN
export const RESET_PIN = '1234';

export const resetPasswordSchema = z
  .object({
    email,
    pin: z.string().trim().min(1, 'Enter the reset PIN').max(10, 'Enter the reset PIN'),
    password: newPassword,
    confirmPassword: z.string().min(1, 'Confirm your new password'),
  })
  .refine((values) => values.password === values.confirmPassword, {
    path: ['confirmPassword'],
    message: 'Passwords do not match',
  });

const profileFields = {
  fullName: fullName.min(2, 'Enter your full name'),
  phone: phone.regex(/^\+?[\d\s()-]{7,}$/, 'Enter a valid phone number'),
  password: newPassword,
  confirmPassword: z.string().min(1, 'Confirm your password'),
};

const passwordsMatch = (values: { password: string; confirmPassword: string }) =>
  values.password === values.confirmPassword;
const passwordsMismatch = { path: ['confirmPassword'], message: 'Passwords do not match' };

export const completeProfileSchema = z
  .object(profileFields)
  .refine(passwordsMatch, passwordsMismatch);

// An organisation account: the same, with the organisation it creates
export const completeOrganisationSignUpSchema = z
  .object({ ...profileFields, organisation: organisationProfileSchema })
  .refine(passwordsMatch, passwordsMismatch);

// Settings: the account's name and phone number
export const accountDetailsSchema = z.object({
  fullName: fullName.min(1, 'Enter your name'),
  phone,
});

// Settings: change the password while signed in
export const changePasswordSchema = z
  .object({
    current: z.string().min(1, 'Enter your current password'),
    next: newPassword,
    repeat: z.string(),
  })
  .refine((values) => values.next === values.repeat, {
    message: 'The passwords do not match',
    path: ['repeat'],
  });

export type SignInValues = z.infer<typeof signInSchema>;
export type SignUpValues = z.infer<typeof signUpSchema>;
export type ResetPasswordValues = z.infer<typeof resetPasswordSchema>;
export type CompleteProfileValues = z.infer<typeof completeProfileSchema>;
export type CompleteOrganisationSignUpValues = z.infer<typeof completeOrganisationSignUpSchema>;
export type AccountDetailsValues = z.infer<typeof accountDetailsSchema>;
export type ChangePasswordValues = z.infer<typeof changePasswordSchema>;
