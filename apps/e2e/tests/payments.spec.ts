import { expect, test } from '@playwright/test';
import {
  catalogueTests,
  chooseTestYourSkills,
  emailFor,
  payOnFakePaystack,
  signUp,
} from './support';

const STARTER_CREDITS = 5;

test('a person buys credits on Paystack and a paid test spends them', async ({ page }) => {
  await signUp(page, { email: emailFor('buyer'), fullName: 'Bayo Buyer' });
  await chooseTestYourSkills(page);

  await page.goto('/pricing');
  await page
    .getByRole('article', { name: 'Starter', exact: true })
    .getByRole('button', { name: 'Buy' })
    .click();
  await payOnFakePaystack(page);
  await expect(
    page.getByText(`${STARTER_CREDITS} credits were added to your account.`),
  ).toBeVisible();

  await page.goto('/credits');
  await expect(page.getByText(`You have ${STARTER_CREDITS} credits.`)).toBeVisible();

  const paidTest = (await catalogueTests(page)).find(
    (test) => test.price_credits > 0 && test.price_credits <= STARTER_CREDITS,
  );
  if (!paidTest) throw new Error('the seed has no test the Starter pack pays for');
  await page.goto(`/tests/${paidTest.test_id}`);
  await page.getByRole('button', { name: 'Start test' }).click();
  await expect(page.getByText(/^Question 1 of \d+$/)).toBeVisible();

  const left = STARTER_CREDITS - paidTest.price_credits;
  await page.goto('/credits');
  await expect(
    page.getByText(`You have ${left} ${left === 1 ? 'credit' : 'credits'}.`),
  ).toBeVisible();
});
