import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { SiteHeader } from './SiteHeader';

describe('SiteHeader', () => {
  it('offers a log in to visitors', () => {
    render(<SiteHeader currentPath="/" signedIn={false} />);

    expect(screen.getByRole('link', { name: 'Log in' })).toHaveAttribute('href', '/sign-in');
    expect(screen.queryByRole('link', { name: 'Go to dashboard' })).not.toBeInTheDocument();
  });

  it('takes someone signed in back to their dashboard', () => {
    render(<SiteHeader currentPath="/" signedIn />);

    expect(screen.queryByRole('link', { name: 'Log in' })).not.toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Go to dashboard' })).toHaveAttribute(
      'href',
      '/dashboard',
    );
  });

  it('links each group to its page and marks the current one', () => {
    render(<SiteHeader currentPath="/for-recruiters" signedIn={false} />);

    const current = screen.getByRole('link', { name: 'For Recruiters' });
    expect(current).toHaveAttribute('href', '/for-recruiters');
    expect(current).toHaveAttribute('aria-current', 'page');
    expect(screen.getByRole('link', { name: 'For Individuals' })).not.toHaveAttribute(
      'aria-current',
    );
    expect(screen.getByRole('link', { name: 'CareerLine AI home' })).toHaveAttribute('href', '/');
  });

  it('opens and closes the mobile menu', async () => {
    const user = userEvent.setup();
    render(<SiteHeader currentPath="/" signedIn={false} />);

    await user.click(screen.getByRole('button', { name: 'Open menu' }));
    expect(screen.getByRole('button', { name: 'Close menu' })).toHaveAttribute(
      'aria-expanded',
      'true',
    );
    expect(screen.getAllByRole('link', { name: 'Log in' })).toHaveLength(2);

    await user.keyboard('{Escape}');
    expect(screen.getByRole('button', { name: 'Open menu' })).toHaveAttribute(
      'aria-expanded',
      'false',
    );
  });
});
