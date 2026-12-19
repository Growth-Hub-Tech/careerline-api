import { expect, test } from '@playwright/test';
import { LANDING_URL } from './support';

test('the landing page loads and leads to sign-up', async ({ page }) => {
  await page.goto(LANDING_URL);
  await expect(page.getByRole('heading', { level: 1 })).toBeVisible();
  await expect(page.locator('a[href="/sign-up"]:visible').first()).toBeVisible();
});
