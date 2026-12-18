import { expect, test } from '@playwright/test';
import {
  buyStarterPack,
  cancelOnFakePaystack,
  catalogueTests,
  chooseTestYourSkills,
  emailFor,
  expectCredits,
  payOnFakePaystack,
  signUp,
  STARTER_CREDITS,
} from './support';

test('a person without enough credits buys them from the test and comes back to start it', async ({
  page,
}) => {
  await signUp(page, { email: emailFor('buyer'), fullName: 'Bayo Buyer' });
  await chooseTestYourSkills(page);
  const paidTest = (await catalogueTests(page)).find(
    (test) => test.price_credits > 0 && test.price_credits <= STARTER_CREDITS,
  );
  if (!paidTest) throw new Error('the seed has no test the Starter pack pays for');

  await page.goto(`/tests/${paidTest.test_id}`);
  await expect(page.getByRole('heading', { name: 'Payment needed' })).toBeVisible();
  await page.getByRole('link', { name: 'Buy credits' }).click();
  await buyStarterPack(page);
  await payOnFakePaystack(page);
  await expect(
    page.getByText(`${STARTER_CREDITS} credits were added to your account.`),
  ).toBeVisible();

  await page.getByRole('link', { name: 'Continue' }).click();
  await expect(page).toHaveURL(new RegExp(`/tests/${paidTest.test_id}$`));
  await page.getByRole('button', { name: 'Start test' }).click();
  await expect(page.getByText(/^Question 1 of \d+$/)).toBeVisible();
  await expectCredits(page, STARTER_CREDITS - paidTest.price_credits);
});

test('a cancelled payment adds no credits, and paying again does', async ({ page }) => {
  await signUp(page, { email: emailFor('canceller'), fullName: 'Chidi Canceller' });
  await chooseTestYourSkills(page);

  await page.goto('/pricing');
  await buyStarterPack(page);
  await cancelOnFakePaystack(page);
  await expect(page.getByRole('heading', { name: 'Payment received' })).toHaveCount(0);
  await expectCredits(page, 0);

  await page.goto('/pricing');
  await buyStarterPack(page);
  await payOnFakePaystack(page);
  await expectCredits(page, STARTER_CREDITS);
});
