import * as z from 'zod';

// Recruiters: send a test to a candidate (a new email becomes a candidate first)
export const assignTestSchema = z.object({
  fullName: z.string().trim().min(1, 'Enter the candidate’s name'),
  email: z.string().trim().email('Enter a valid email address'),
  testId: z.string().min(1, 'Pick the test to send'),
  expiresInDays: z.string(),
});

export type AssignTestValues = z.infer<typeof assignTestSchema>;

// An organisation's own details (sign-up and Settings). The API keeps names unique (409
// organisation_name_taken) ignoring case, spacing and Unicode form; normaliseOrganisationName
// is the same rule, for hints only.
const ORGANISATION_LIMITS = {
  name: 160,
  description: 1000,
  industry: 80,
  size: 40,
  website: 200,
  email: 100,
  country: 80,
} as const;

const optionalText = (limit: number) =>
  z.string().trim().max(limit, `Use ${limit} characters or fewer`);

export const organisationProfileSchema = z.object({
  name: z
    .string()
    .trim()
    .min(1, 'Enter the organisation’s name')
    .max(ORGANISATION_LIMITS.name, `Use ${ORGANISATION_LIMITS.name} characters or fewer`),
  description: optionalText(ORGANISATION_LIMITS.description),
  industry: optionalText(ORGANISATION_LIMITS.industry),
  size: optionalText(ORGANISATION_LIMITS.size),
  website: optionalText(ORGANISATION_LIMITS.website).refine(
    (value) => value === '' || /^https?:\/\/[^\s.]+\.[^\s]+$/i.test(value),
    'Enter the full address, starting with https://',
  ),
  contactEmail: optionalText(ORGANISATION_LIMITS.email).refine(
    (value) => value === '' || z.email().safeParse(value).success,
    'Enter a valid email address',
  ),
  country: optionalText(ORGANISATION_LIMITS.country),
});

export type OrganisationProfileValues = z.infer<typeof organisationProfileSchema>;

export const EMPTY_ORGANISATION_PROFILE: OrganisationProfileValues = {
  name: '',
  description: '',
  industry: '',
  size: '',
  website: '',
  contactEmail: '',
  country: '',
};

// The form's values as the API takes them: an empty optional field is null (cleared)
export const toOrganisationProfile = (values: OrganisationProfileValues) => {
  const orNull = (value: string) => (value.trim() === '' ? null : value.trim());
  return {
    name: values.name.trim(),
    description: orNull(values.description),
    industry: orNull(values.industry),
    size: orNull(values.size),
    website: orNull(values.website),
    contact_email: orNull(values.contactEmail),
    country: orNull(values.country),
  };
};

export const normaliseOrganisationName = (name: string) =>
  name.normalize('NFKC').replace(/\s+/g, ' ').trim().toLowerCase();
