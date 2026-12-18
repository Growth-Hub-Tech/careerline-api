import { expect, test, type Page } from '@playwright/test';
import { api, emailFor, fillSignUp, freeTests, signUp, unique } from './support';

interface Assessment {
  readonly assessment_id: number;
  readonly latest_version: { readonly version_id: number };
}

/**
 * Builds and publishes a two-question assessment through the API: the builder's screens have
 * their own component tests, and this journey is about what happens around it.
 */
const publishAssessment = async (page: Page, organisationId: number) => {
  const skills = [...new Set((await freeTests(page)).map((test) => test.skill_id))].slice(0, 2);
  expect(skills, 'the seed has two free skills').toHaveLength(2);
  const base = `/organisations/${organisationId}/assessments`;
  const created = await api<Assessment>(page, 'POST', base, {
    name: 'E2E analyst screen',
    description: 'Made by the browser journeys',
    settings: {
      skill_ids: skills,
      expected_level: 'MID',
      question_formats: ['single_choice'],
      question_count: 2,
      difficulty: { easy: 100, medium: 0, hard: 0 },
      time_limit_minutes: 20,
      passing_score: 50,
    },
  });
  const version = `${base}/${created.assessment_id}/versions/${created.latest_version.version_id}`;
  for (const skillId of skills) {
    await api(page, 'POST', `${version}/questions`, {
      skill_id: skillId,
      format: 'single_choice',
      difficulty: 'easy',
      prompt: `Which option is right for skill ${skillId}?`,
      options: ['Right', 'Wrong', 'Also wrong'],
      correct: [0],
    });
  }
  await api(page, 'POST', `${version}/approve`);
  await api(page, 'POST', `${version}/publish`);
  return created.assessment_id;
};

test('an organisation invites a candidate who consents, takes the assessment and is seen only by that organisation', async ({
  browser,
  page,
}) => {
  const organisation = unique('E2E Org');
  await signUp(page, { email: emailFor('owner'), fullName: 'Olu Owner', organisation });

  const rivalPage = await browser.newPage();
  await rivalPage.goto('/sign-up?account=organisation');
  await fillSignUp(rivalPage, {
    email: emailFor('copycat'),
    fullName: 'Copy Cat',
    organisation: organisation.toUpperCase(),
  });
  await expect(
    rivalPage.getByText('An organisation with this name already has an account.'),
  ).toBeVisible();

  const me = await api<{ organisation_id: number }>(page, 'GET', '/accounts/me');
  const assessmentId = await publishAssessment(page, me.organisation_id);
  const candidateEmail = emailFor('candidate');
  const invitation = await api<{ invite_url: string }>(
    page,
    'POST',
    `/organisations/${me.organisation_id}/assessments/${assessmentId}/invitations`,
    { email: candidateEmail, full_name: 'Bola Candidate' },
  );

  const candidate = await browser.newPage();
  await candidate.goto(invitation.invite_url);
  await candidate.getByRole('link', { name: 'Create Account and Continue' }).click();
  await fillSignUp(candidate, { email: candidateEmail, fullName: 'Bola Candidate' });
  await expect(candidate).not.toHaveURL(/\/(sign-up|complete-profile)/);
  await candidate.goto(invitation.invite_url);
  const start = candidate.getByRole('button', { name: 'Start Test Now' });
  await expect(start).toBeVisible();
  for (const consent of await candidate.getByRole('checkbox').all()) await consent.check();
  await expect(start).toBeEnabled();
  await start.click();
  await expect(candidate).toHaveURL(/\/assessment-attempts\/\d+/);

  const questions = candidate.locator('ol > li');
  await expect(questions).toHaveCount(2);
  for (const question of await questions.all()) await question.locator('label').first().click();
  await candidate.getByRole('button', { name: 'Submit my answers' }).click();
  await candidate.getByRole('button', { name: 'Submit', exact: true }).click();
  await expect(candidate.getByRole('heading', { name: /You have submitted/ })).toBeVisible();

  await page.goto(`/assessments/${assessmentId}`);
  await page.getByRole('tab', { name: 'Results' }).click();
  await expect(page.getByText('Bola Candidate').first()).toBeVisible();

  await rivalPage.getByLabel('Organisation name').fill(unique('E2E Rival'));
  await rivalPage.getByRole('button', { name: 'Continue', exact: true }).click();
  await expect(rivalPage).not.toHaveURL(/\/(sign-up|complete-profile)/);
  await rivalPage.goto(`/assessments/${assessmentId}`);
  await expect(rivalPage).toHaveURL(/page-not-found/);
  await expect(rivalPage.getByText('Bola Candidate')).toHaveCount(0);
});
