import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { TopBar } from './TopBar';

describe('TopBar', () => {
  it('shows the title and actions in a banner', () => {
    render(<TopBar title="CareerLine admin" actions={<button type="button">Sign out</button>} />);

    expect(screen.getByRole('banner')).toHaveTextContent('CareerLine admin');
    expect(screen.getByRole('button', { name: 'Sign out' })).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Open navigation' })).not.toBeInTheDocument();
  });

  it('has a menu button that reports whether the navigation is open', async () => {
    const onMenuClick = vi.fn();
    render(<TopBar title="Admin" onMenuClick={onMenuClick} menuExpanded menuControls="nav" />);

    const button = screen.getByRole('button', { name: 'Open navigation' });
    expect(button).toHaveAttribute('aria-expanded', 'true');
    expect(button).toHaveAttribute('aria-controls', 'nav');
    await userEvent.setup().click(button);
    expect(onMenuClick).toHaveBeenCalledOnce();
  });
});
