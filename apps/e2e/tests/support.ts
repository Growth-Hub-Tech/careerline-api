import { expect, type Page } from '@playwright/test';

const env = (name: string): string => {
  const value = process.env[name];
  if (!value) throw new Error(`${name} is not set: run the journeys with make e2e`);
  return value;
};

export const WEB_URL = env('E2E_WEB_URL');
export const LANDING_URL = env('E2E_LANDING_URL');
export const ADMIN_URL = env('E2E_ADMIN_URL');
export const API_URL = env('E2E_API_URL');
export const ADMIN_EMAIL = env('E2E_ADMIN_EMAIL');
export const ADMIN_PASSWORD = env('E2E_ADMIN_PASSWORD');

export const PASSWORD = 'E2e-Strong-Password-1';

/** Every run starts on an empty database, but a unique suffix keeps reruns of one spec apart. */
export const unique = (label: string) => `${label}-${Date.now()}`;

export const emailFor = (label: string) => `${unique(label)}@e2e.example.com`;

interface SignUp {
  readonly email: string;
  readonly fullName: string;
  readonly organisation?: string;
}

/** Fills the two sign-up steps. The email step is skipped when an invitation already filled it. */
export const fillSignUp = async (page: Page, { email, fullName, organisation }: SignUp) => {
  const emailField = page.getByLabel('Email');
  if (await emailField.isEditable()) await emailField.fill(email);
  await page.getByRole('button', { name: 'Continue with email' }).click();
  await page.getByLabel('Full name').fill(fullName);
  await page.getByLabel('Phone number').fill('+234 801 234 5678');
  await page.getByRole('textbox', { name: 'Password', exact: true }).fill(PASSWORD);
  await page.getByRole('textbox', { name: 'Confirm Password' }).fill(PASSWORD);
  if (organisation) await page.getByLabel('Organisation name').fill(organisation);
  await page.getByRole('button', { name: 'Continue', exact: true }).click();
};

export const signUp = async (page: Page, details: SignUp) => {
  await page.goto(details.organisation ? '/sign-up?account=organisation' : '/sign-up');
  await fillSignUp(page, details);
  await expect(page).not.toHaveURL(/\/(sign-up|complete-profile)/);
};

export const signIn = async (page: Page, email: string) => {
  await page.goto('/sign-in');
  await page.getByLabel('Email').fill(email);
  await page.getByRole('textbox', { name: 'Password', exact: true }).fill(PASSWORD);
  await page.getByRole('button', { name: /^(Log in|Sign in)$/ }).click();
  await expect(page).not.toHaveURL(/\/sign-in/);
};

/**
 * Calls the API with the page's sign-in cookie. A change carries the website's origin, as the
 * browser would send it, because the API only honours the cookie on changes from its own sites.
 */
export const api = async <T>(page: Page, method: 'GET' | 'POST', path: string, data?: object) => {
  const response = await page.request.fetch(`${API_URL}${path}`, {
    method,
    data,
    headers: { Origin: WEB_URL },
  });
  expect(response.ok(), `${method} ${path}: ${await response.text()}`).toBe(true);
  return ((await response.json()) as { data: T }).data;
};

interface Test {
  readonly test_id: number;
  readonly skill_id: number;
  readonly price_credits: number;
}

/** The seeded tests in the catalogue. */
export const catalogueTests = async (page: Page) =>
  (await api<{ items: Test[] }>(page, 'GET', '/tests?limit=100')).items;

/** The seeded tests anyone can take for free. */
export const freeTests = async (page: Page) =>
  (await catalogueTests(page)).filter((test) => test.price_credits === 0);

/** An individual picks "Test your skills" first, or the tests stay closed to them. */
export const chooseTestYourSkills = async (page: Page) => {
  await page.goto('/get-started');
  await page.getByText('Test your skills').click();
  await page.getByRole('button', { name: 'Continue' }).click();
  await expect(page).toHaveURL(/\/tests$/);
};

/** From an open buy dialog: on to the fake Paystack (fake-services.ts), press a button, and back. */
const leaveFakePaystack = async (page: Page, button: 'Pay now' | 'Cancel payment') => {
  await page.getByRole('button', { name: /^Pay / }).click();
  await expect(page.getByRole('heading', { name: 'Fake Paystack' })).toBeVisible();
  await page.getByRole('button', { name: button }).click();
  await expect(page).toHaveURL(/\/payments\/callback\?reference=/);
};

export const payOnFakePaystack = async (page: Page) => {
  await leaveFakePaystack(page, 'Pay now');
  await expect(page.getByRole('heading', { name: 'Payment received' })).toBeVisible();
};

export const cancelOnFakePaystack = (page: Page) => leaveFakePaystack(page, 'Cancel payment');

/** Opens the pricing page's Starter pack: 5 credits. */
export const STARTER_CREDITS = 5;
export const buyStarterPack = async (page: Page) => {
  await page
    .getByRole('article', { name: 'Starter', exact: true })
    .getByRole('button', { name: 'Buy' })
    .click();
};

export const expectCredits = async (page: Page, credits: number) => {
  await page.goto('/credits');
  await expect(
    page.getByText(`You have ${credits} ${credits === 1 ? 'credit' : 'credits'}.`),
  ).toBeVisible();
};
