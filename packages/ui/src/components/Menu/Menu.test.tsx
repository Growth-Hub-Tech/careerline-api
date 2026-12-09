import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Menu } from './Menu';

const setup = () => {
  const resend = vi.fn();
  const revoke = vi.fn();
  render(
    <>
      <Menu
        label="Actions"
        items={[
          { id: 'resend', label: 'Resend', onSelect: resend },
          { id: 'copy', label: 'Copy link', onSelect: vi.fn(), disabled: true },
          { id: 'revoke', label: 'Revoke', onSelect: revoke, tone: 'danger' },
        ]}
      />
      <button type="button">Elsewhere</button>
    </>,
  );
  return { user: userEvent.setup(), resend, revoke };
};

describe('Menu', () => {
  it('opens from the button and focuses the first item', async () => {
    const { user } = setup();
    const button = screen.getByRole('button', { name: 'Actions' });

    expect(button).toHaveAttribute('aria-expanded', 'false');
    await user.click(button);

    expect(button).toHaveAttribute('aria-expanded', 'true');
    expect(screen.getByRole('menuitem', { name: 'Resend' })).toHaveFocus();
  });

  it('skips disabled items with the arrows and wraps', async () => {
    const { user } = setup();
    await user.click(screen.getByRole('button', { name: 'Actions' }));

    await user.keyboard('{ArrowDown}');
    expect(screen.getByRole('menuitem', { name: 'Revoke' })).toHaveFocus();
    await user.keyboard('{ArrowDown}');
    expect(screen.getByRole('menuitem', { name: 'Resend' })).toHaveFocus();
    await user.keyboard('{End}');
    expect(screen.getByRole('menuitem', { name: 'Revoke' })).toHaveFocus();
  });

  it('runs the chosen item and closes, returning focus', async () => {
    const { user, revoke } = setup();
    const button = screen.getByRole('button', { name: 'Actions' });
    button.focus();

    await user.keyboard('{ArrowUp}');
    await user.keyboard('{Enter}');

    expect(revoke).toHaveBeenCalledOnce();
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
    expect(button).toHaveFocus();
  });

  it('closes on Escape and on a click outside', async () => {
    const { user } = setup();
    const button = screen.getByRole('button', { name: 'Actions' });

    await user.click(button);
    await user.keyboard('{Escape}');
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
    expect(button).toHaveFocus();

    await user.click(button);
    await user.click(screen.getByRole('button', { name: 'Elsewhere' }));
    expect(screen.queryByRole('menu')).not.toBeInTheDocument();
  });
});
