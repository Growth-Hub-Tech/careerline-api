import type { Profile } from '@careerline/shared';
import { profileSchema, profileUpdate, profileValues, type ProfileValues } from './profile';

const EMPTY: ProfileValues = {
  headline: '',
  currentRole: '',
  yearsExperience: '',
  location: '',
  linkedinUrl: '',
  weeklyHours: '',
  budget: '',
  goals: '',
  shareWithRecruiters: false,
};

const messagesOf = (values: Partial<ProfileValues>) => {
  const result = profileSchema.safeParse({ ...EMPTY, ...values });
  return result.success ? [] : result.error.issues.map((issue) => issue.message);
};

describe('profileSchema', () => {
  it('accepts an empty profile', () => {
    expect(messagesOf({})).toEqual([]);
  });

  it('wants a LinkedIn link', () => {
    expect(messagesOf({ linkedinUrl: 'https://example.com/me' })).toEqual([
      'Use a LinkedIn link, starting with https://www.linkedin.com/',
    ]);
    expect(messagesOf({ linkedinUrl: 'https://www.linkedin.com/in/ada' })).toEqual([]);
  });

  it('checks the numbers the API allows', () => {
    expect(messagesOf({ yearsExperience: '61' })).toEqual(['Enter 60 or less']);
    expect(messagesOf({ weeklyHours: 'ten' })).toEqual(['Enter hours as a whole number']);
  });

  it('allows up to 10 goals', () => {
    const goals = Array.from({ length: 11 }, (_, index) => `Goal ${index + 1}`).join('\n');
    expect(messagesOf({ goals })).toEqual(['List 10 goals or fewer, one per line']);
  });
});

describe('profileUpdate', () => {
  it('turns the form into the API body, clearing empty fields', () => {
    expect(
      profileUpdate({
        ...EMPTY,
        headline: ' Data analyst ',
        yearsExperience: '3',
        goals: 'Learn SQL\n\n Get a data job ',
        budget: 'under_50k',
        shareWithRecruiters: true,
      }),
    ).toEqual({
      headline: 'Data analyst',
      current_role: null,
      years_experience: 3,
      location: null,
      linkedin_url: null,
      weekly_hours: null,
      budget: 'under_50k',
      goals: ['Learn SQL', 'Get a data job'],
      visibility: 'recruiters',
    });
  });
});

describe('profileValues', () => {
  it('fills the form from the saved profile', () => {
    const profile = {
      headline: null,
      current_role: 'Analyst',
      years_experience: 0,
      location: null,
      linkedin_url: null,
      weekly_hours: 10,
      budget: null,
      goals: ['Learn SQL'],
      visibility: 'private',
    } as unknown as Profile;

    expect(profileValues(profile)).toMatchObject({
      currentRole: 'Analyst',
      yearsExperience: '0',
      weeklyHours: '10',
      goals: 'Learn SQL',
      shareWithRecruiters: false,
    });
  });
});
