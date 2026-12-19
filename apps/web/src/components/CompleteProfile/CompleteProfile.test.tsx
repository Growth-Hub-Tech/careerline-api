import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { ApiError } from '@careerline/shared';
import { rememberPendingEmail, useRegister, useUserStore } from '../../lib/user';
import { RedirectSignedIn } from '../../routes/guards/RedirectSignedIn';
import { CompleteProfile } from './CompleteProfile';

const mutateAsync = vi.fn();

vi.mock('../../lib/user', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../lib/user')>()),
  useRegister: vi.fn(),
}));

const setup = () =>
  render(
    <MemoryRouter initialEntries={['/complete-profile']}>
      <Routes>
        <Route element={<RedirectSignedIn />}>
          <Route path="/complete-profile" element={<CompleteProfile />} />
        </Route>
        <Route path="/dashboard" element={<p>Dashboard</p>} />
      </Routes>
    </MemoryRouter>,
  );

const fillAccount = async () => {
  await userEvent.type(screen.getByLabelText('Full name'), 'Ada Obi');
  await userEvent.type(screen.getByLabelText('Phone number'), '08012345678');
  await userEvent.type(screen.getByLabelText('Password'), 'secret123');
  await userEvent.type(screen.getByLabelText('Confirm Password'), 'secret123');
};

beforeEach(() => {
  vi.mocked(useRegister).mockReturnValue({ mutateAsync } as unknown as ReturnType<
    typeof useRegister
  >);
  rememberPendingEmail('owner@example.com', {
    accountType: 'organisation',
    referralCode: 'abc123',
  });
});

afterEach(() => {
  window.sessionStorage.clear();
  mutateAsync.mockReset();
  useUserStore.setState({ user: null });
});

describe('CompleteProfile for an organisation', () => {
  it('needs the organisation’s name', async () => {
    setup();
    await fillAccount();
    await userEvent.click(screen.getByRole('button', { name: 'Continue' }));

    expect(await screen.findByText('Enter the organisation’s name')).toBeInTheDocument();
    expect(mutateAsync).not.toHaveBeenCalled();
  });

  it('creates the account with its organisation and goes to the dashboard', async () => {
    mutateAsync.mockImplementation(() => {
      useUserStore.setState({
        user: { name: 'Ada Obi', email: 'owner@example.com', userType: 'organization' },
      });
      return Promise.resolve();
    });
    setup();
    await fillAccount();
    await userEvent.type(screen.getByLabelText('Organisation name'), '  Acme   Ltd ');
    await userEvent.click(screen.getByRole('button', { name: 'Continue' }));

    expect(await screen.findByText('Dashboard')).toBeInTheDocument();
    expect(mutateAsync).toHaveBeenCalledWith(
      expect.objectContaining({
        email: 'owner@example.com',
        referralCode: 'abc123',
        organisation: expect.objectContaining({ name: 'Acme   Ltd', website: null }),
      }),
    );
  });

  it('asks for another name when an organisation already has it', async () => {
    mutateAsync.mockRejectedValue(
      new ApiError({ status: 409, message: 'Taken', code: 'organisation_name_taken' }),
    );
    setup();
    await fillAccount();
    await userEvent.type(screen.getByLabelText('Organisation name'), 'Acme');
    await userEvent.click(screen.getByRole('button', { name: 'Continue' }));

    expect(
      await screen.findByText(
        'An organisation with this name already has an account. Choose another name.',
      ),
    ).toBeInTheDocument();
  });
});
