import {
  EMPTY_ORGANISATION_PROFILE,
  normaliseOrganisationName,
  organisationProfileSchema,
  toOrganisationProfile,
} from './organisation';

describe('organisationProfileSchema', () => {
  const valid = { ...EMPTY_ORGANISATION_PROFILE, name: '  Acme Ltd ' };

  it('needs a name and accepts the optional fields empty', () => {
    expect(organisationProfileSchema.safeParse(valid).success).toBe(true);
    expect(organisationProfileSchema.safeParse({ ...valid, name: '   ' }).success).toBe(false);
  });

  it('checks the website and contact email only when given', () => {
    const parse = (changes: object) =>
      organisationProfileSchema.safeParse({ ...valid, ...changes }).success;
    expect(parse({ website: 'https://acme.com' })).toBe(true);
    expect(parse({ website: 'acme' })).toBe(false);
    expect(parse({ contactEmail: 'hello@acme.com' })).toBe(true);
    expect(parse({ contactEmail: 'hello' })).toBe(false);
  });

  it('sends empty optional fields as null and trims the rest', () => {
    expect(toOrganisationProfile({ ...valid, country: ' Ghana ' })).toEqual({
      name: 'Acme Ltd',
      description: null,
      industry: null,
      size: null,
      website: null,
      contact_email: null,
      country: 'Ghana',
    });
  });

  it('compares names as the API does (for hints only)', () => {
    expect(normaliseOrganisationName('  ACME   Ltd')).toBe('acme ltd');
    expect(normaliseOrganisationName('Ａｃｍｅ')).toBe('acme');
  });
});
