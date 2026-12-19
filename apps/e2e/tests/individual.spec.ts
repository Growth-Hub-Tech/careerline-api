import { expect, test } from '@playwright/test';
import { FAKE_AI_OBJECTIVE } from '../fake-answers.ts';
import { chooseTestYourSkills, emailFor, freeTests, signIn, signUp } from './support';

test('a person signs up, takes a test, follows the AI learning path and shares a verifiable result', async ({
  browser,
  page,
  context,
}) => {
  const email = emailFor('learner');
  await signUp(page, { email, fullName: 'Ada Learner' });
  await chooseTestYourSkills(page);

  const [freeTest] = await freeTests(page);
  expect(freeTest, 'the seed has a free test').toBeDefined();
  await page.goto(`/tests/${freeTest.test_id}`);
  await page.getByRole('button', { name: 'Start test' }).click();

  // Always the first option: some answers are wrong, so the result has weaknesses to learn from
  const progress = page.getByText(/^Question \d+ of \d+$/);
  while (!/\/reports\//.test(page.url())) {
    const before = await progress.textContent();
    await page.locator('label:has(input[type="radio"])').first().click();
    await page.getByRole('button', { name: /^(Save & Next|Submit test)$/ }).click();
    await expect(async () => {
      const moved = /\/reports\//.test(page.url()) || (await progress.textContent()) !== before;
      expect(moved).toBe(true);
    }).toPass();
  }
  await expect(page.getByText('Overall score')).toBeAttached();

  const learningPath = page.getByRole('link', { name: 'Open your learning path' });
  await expect(learningPath).toBeVisible();
  await learningPath.click();
  await expect(page).toHaveURL(/\/learning\/\d+/);
  // The AI's study plan replaces the plain one in a background job after the test
  await expect(async () => {
    await page.reload();
    await expect(page.getByText(FAKE_AI_OBJECTIVE).first()).toBeVisible({ timeout: 2_000 });
  }).toPass({ timeout: 30_000 });
  await page.goBack();

  await context.grantPermissions(['clipboard-read', 'clipboard-write']);
  const isPublic = page.getByLabel('Public: anyone with the link can verify this result');
  await isPublic.click();
  await expect(isPublic).toBeChecked();
  await page.getByRole('button', { name: 'Copy verification link' }).click();
  await expect(page.getByRole('button', { name: 'Link copied' })).toBeVisible();
  const verifyUrl = await page.evaluate(() => navigator.clipboard.readText());
  expect(verifyUrl).toMatch(/\/verify\/.+/);

  const visitor = await browser.newPage();
  await visitor.goto(verifyUrl);
  await expect(visitor.getByRole('heading', { level: 1 })).toBeVisible();
  await expect(visitor.getByText(/could not be checked|No public result|withdrawn/)).toHaveCount(0);
  await visitor.close();

  const again = await browser.newPage();
  await signIn(again, email);
  await again.close();
});
