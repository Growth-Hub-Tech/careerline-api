import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { readPendingEmail, readPendingSignUp } from '../../lib/user';
import { SignUp } from './SignUp';

const setup = (url = '/sign-up') =>
  render(
    <MemoryRouter initialEntries={[url]}>
      <Routes>
        <Route path="/sign-up" element={<SignUp />} />
        <Route path="*" element={<p>Next step</p>} />
      </Routes>
    </MemoryRouter>,
  );

afterEach(() => window.sessionStorage.clear());

describe('SignUp', () => {
  it('signs up an individual by default', async () => {
    setup();
    await userEvent.type(screen.getByLabelText('Email'), 'skye@example.com');
    await userEvent.click(screen.getByRole('button', { name: 'Continue with email' }));

    expect(await screen.findByText('Next step')).toBeInTheDocument();
    expect(readPendingEmail()).toBe('skye@example.com');
    expect(readPendingSignUp()).toEqual({ accountType: 'individual', referralCode: undefined });
  });

  it('keeps the organisation choice and the referral code for the next step', async () => {
    setup('/sign-up?ref=abc123');
    await userEvent.click(screen.getByRole('radio', { name: /My organisation/ }));
    await userEvent.type(screen.getByLabelText('Email'), 'owner@example.com');
    await userEvent.click(screen.getByRole('button', { name: 'Continue with email' }));

    expect(await screen.findByText('Next step')).toBeInTheDocument();
    expect(readPendingSignUp()).toEqual({ accountType: 'organisation', referralCode: 'abc123' });
  });
});
