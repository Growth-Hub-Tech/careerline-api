import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { Tabs } from './Tabs';

const items = [
  { id: 'usage', label: 'Usage', content: <p>Usage panel</p> },
  { id: 'cost', label: 'Cost', content: <p>Cost panel</p> },
  { id: 'errors', label: 'Errors', content: <p>Errors panel</p> },
];

describe('Tabs', () => {
  it('shows the first panel and links it to its tab', () => {
    render(<Tabs items={items} label="AI" />);

    const tab = screen.getByRole('tab', { name: 'Usage' });
    expect(tab).toHaveAttribute('aria-selected', 'true');
    expect(screen.getByRole('tabpanel', { name: 'Usage' })).toHaveTextContent('Usage panel');
    expect(screen.getByRole('tablist', { name: 'AI' })).toBeInTheDocument();
  });

  it('keeps only the selected tab in the tab order', () => {
    render(<Tabs items={items} label="AI" />);

    expect(screen.getByRole('tab', { name: 'Usage' })).toHaveAttribute('tabindex', '0');
    expect(screen.getByRole('tab', { name: 'Cost' })).toHaveAttribute('tabindex', '-1');
  });

  it('moves with the arrow keys, wraps, and jumps with Home and End', async () => {
    const user = userEvent.setup();
    const onChange = vi.fn();
    render(<Tabs items={items} label="AI" onChange={onChange} />);

    await user.click(screen.getByRole('tab', { name: 'Usage' }));
    await user.keyboard('{ArrowRight}');
    expect(screen.getByRole('tab', { name: 'Cost' })).toHaveFocus();
    expect(screen.getByRole('tabpanel')).toHaveTextContent('Cost panel');

    await user.keyboard('{End}');
    expect(screen.getByRole('tab', { name: 'Errors' })).toHaveAttribute('aria-selected', 'true');
    await user.keyboard('{ArrowRight}');
    expect(screen.getByRole('tab', { name: 'Usage' })).toHaveFocus();
    await user.keyboard('{ArrowLeft}');
    expect(screen.getByRole('tab', { name: 'Errors' })).toHaveFocus();
    await user.keyboard('{Home}');
    expect(onChange).toHaveBeenLastCalledWith('usage');
  });

  it('follows a controlled value', () => {
    render(<Tabs items={items} label="AI" value="errors" />);

    expect(screen.getByRole('tabpanel')).toHaveTextContent('Errors panel');
  });
});
