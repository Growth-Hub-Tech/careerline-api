import { expect, test } from '@playwright/test';
import { ADMIN_EMAIL, ADMIN_PASSWORD, ADMIN_URL, API_URL, emailFor, signUp } from './support';

test('the seeded admin replaces the temporary password and sees the dashboard', async ({
  page,
}) => {
  await page.goto(`${ADMIN_URL}/sign-in`);
  await page.getByLabel('Email').fill(ADMIN_EMAIL);
  await page.getByRole('textbox', { name: 'Password', exact: true }).fill(ADMIN_PASSWORD);
  await page.getByRole('button', { name: 'Sign in' }).click();

  await page.getByRole('textbox', { name: 'Current password', exact: true }).fill(ADMIN_PASSWORD);
  await page
    .getByRole('textbox', { name: 'New password', exact: true })
    .fill('Fresh-staff-passphrase-2');
  await page
    .getByRole('textbox', { name: 'Repeat the new password', exact: true })
    .fill('Fresh-staff-passphrase-2');
  await page.getByRole('button', { name: 'Save password' }).click();
  await expect(page).not.toHaveURL(/password/);

  await page.goto(`${ADMIN_URL}/dashboard`);
  await expect(page.getByRole('heading', { name: 'Dashboard' })).toBeVisible();
  await expect(page.getByText('Individual accounts')).toBeVisible();
});

test("a learner's session never opens the admin area", async ({ page }) => {
  await signUp(page, { email: emailFor('curious'), fullName: 'Curious Learner' });
  const response = await page.request.get(`${API_URL}/admin/dashboard`);
  expect(response.status()).toBe(401);

  await page.goto(`${ADMIN_URL}/dashboard`);
  await expect(page).toHaveURL(/\/sign-in/);
});
