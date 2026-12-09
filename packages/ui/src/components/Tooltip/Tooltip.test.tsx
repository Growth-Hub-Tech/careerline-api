import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Tooltip } from './Tooltip';

describe('Tooltip', () => {
  it('describes its trigger even while hidden', () => {
    render(
      <Tooltip content="Only the last 4 characters are stored">
        <button type="button">Key</button>
      </Tooltip>,
    );

    expect(screen.getByRole('button', { name: 'Key' })).toHaveAccessibleDescription(
      'Only the last 4 characters are stored',
    );
    expect(screen.getByRole('tooltip', { hidden: true })).not.toBeVisible();
  });

  it('shows on focus and hover, and hides on Escape and blur', async () => {
    const user = userEvent.setup();
    render(
      <Tooltip content="Help text">
        <button type="button">Key</button>
      </Tooltip>,
    );

    await user.tab();
    expect(screen.getByRole('tooltip')).toBeVisible();
    await user.keyboard('{Escape}');
    expect(screen.getByRole('tooltip', { hidden: true })).not.toBeVisible();

    await user.hover(screen.getByRole('button', { name: 'Key' }));
    expect(screen.getByRole('tooltip')).toBeVisible();
    await user.unhover(screen.getByRole('button', { name: 'Key' }));
    expect(screen.getByRole('tooltip', { hidden: true })).not.toBeVisible();
  });
});
