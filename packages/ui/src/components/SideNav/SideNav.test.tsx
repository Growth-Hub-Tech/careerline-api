import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter } from 'react-router-dom';
import { SideNav } from './SideNav';

describe('SideNav', () => {
  it('groups links under labelled lists and marks the current page', async () => {
    const onNavigate = vi.fn();
    render(
      <MemoryRouter initialEntries={['/ai/usage']}>
        <SideNav
          label="Admin"
          onNavigate={onNavigate}
          groups={[
            { items: [{ to: '/', label: 'Overview', end: true }] },
            {
              label: 'AI',
              items: [
                { to: '/ai/settings', label: 'Settings' },
                { to: '/ai/usage', label: 'Usage' },
              ],
            },
          ]}
        />
      </MemoryRouter>,
    );

    expect(screen.getByRole('navigation', { name: 'Admin' })).toBeInTheDocument();
    expect(screen.getByRole('list', { name: 'AI' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Usage' })).toHaveAttribute('aria-current', 'page');
    expect(screen.getByRole('link', { name: 'Overview' })).not.toHaveAttribute('aria-current');

    await userEvent.setup().click(screen.getByRole('link', { name: 'Settings' }));
    expect(onNavigate).toHaveBeenCalledOnce();
  });
});
