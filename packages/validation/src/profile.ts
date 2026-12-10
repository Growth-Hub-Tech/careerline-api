import * as z from 'zod';
import type { Budget, Profile, ProfileUpdate } from '@careerline/shared';

// The limits the API checks (app/schemas/profile.py)
const LINKEDIN = /^https:\/\/([a-z]{2,3}\.)?linkedin\.com\//i;
const MAX_GOALS = 10;

const text = (limit: number) => z.string().trim().max(limit, `Use ${limit} characters or fewer`);

const wholeNumber = (max: number, label: string) =>
  z
    .string()
    .trim()
    .refine((value) => value === '' || /^\d+$/.test(value), `Enter ${label} as a whole number`)
    .refine((value) => !/^\d+$/.test(value) || Number(value) <= max, `Enter ${max} or less`);

const goalsFrom = (value: string) =>
  value
    .split('\n')
    .map((goal) => goal.trim())
    .filter(Boolean);

export const BUDGET_OPTIONS: readonly { value: Budget | ''; label: string }[] = [
  { value: '', label: 'Not set' },
  { value: 'free_only', label: 'Free programmes only' },
  { value: 'under_50k', label: 'Up to ₦50,000' },
  { value: '50k_to_200k', label: '₦50,000 to ₦200,000' },
  { value: 'over_200k', label: 'More than ₦200,000' },
];

export const profileSchema = z.object({
  headline: text(160),
  currentRole: text(120),
  yearsExperience: wholeNumber(60, 'years'),
  location: text(120),
  linkedinUrl: text(300).refine(
    (value) => value === '' || LINKEDIN.test(value),
    'Use a LinkedIn link, starting with https://www.linkedin.com/',
  ),
  weeklyHours: wholeNumber(80, 'hours'),
  budget: z.enum(['', 'free_only', 'under_50k', '50k_to_200k', 'over_200k']),
  goals: z
    .string()
    .refine(
      (value) => goalsFrom(value).length <= MAX_GOALS,
      `List ${MAX_GOALS} goals or fewer, one per line`,
    )
    .refine(
      (value) => goalsFrom(value).every((goal) => goal.length <= 100),
      'Keep each goal to 100 characters or fewer',
    ),
  shareWithRecruiters: z.boolean(),
});

export type ProfileValues = z.infer<typeof profileSchema>;

const orNull = (value: string) => (value.trim() === '' ? null : value.trim());
const numberOrNull = (value: string) => (value.trim() === '' ? null : Number(value));

export const profileValues = (profile: Profile): ProfileValues => ({
  headline: profile.headline ?? '',
  currentRole: profile.current_role ?? '',
  yearsExperience: profile.years_experience === null ? '' : String(profile.years_experience),
  location: profile.location ?? '',
  linkedinUrl: profile.linkedin_url ?? '',
  weeklyHours: profile.weekly_hours === null ? '' : String(profile.weekly_hours),
  budget: profile.budget ?? '',
  goals: profile.goals.join('\n'),
  shareWithRecruiters: profile.visibility === 'recruiters',
});

// Empty fields clear the saved value
export const profileUpdate = (values: ProfileValues): ProfileUpdate => ({
  headline: orNull(values.headline),
  current_role: orNull(values.currentRole),
  years_experience: numberOrNull(values.yearsExperience),
  location: orNull(values.location),
  linkedin_url: orNull(values.linkedinUrl),
  weekly_hours: numberOrNull(values.weeklyHours),
  budget: values.budget === '' ? null : values.budget,
  goals: goalsFrom(values.goals),
  visibility: values.shareWithRecruiters ? 'recruiters' : 'private',
});
