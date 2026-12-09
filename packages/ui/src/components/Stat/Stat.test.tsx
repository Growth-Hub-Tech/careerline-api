import { render, screen } from '@testing-library/react';
import { Stat } from './Stat';

describe('Stat', () => {
  it('shows the label, value and hint', () => {
    render(<Stat label="AI requests" value="12.9K" hint="Across all providers" />);

    expect(screen.getByText('AI requests')).toBeInTheDocument();
    expect(screen.getByText('12.9K')).toBeInTheDocument();
    expect(screen.getByText('Across all providers')).toBeInTheDocument();
  });

  it('signs the change and colours it by whether it is good news', () => {
    const { rerender } = render(
      <Stat label="Completed" value="40" delta={{ value: 12.5, period: 'last 30 days' }} />,
    );
    expect(screen.getByText('+12.5%')).toHaveClass('text-success');
    expect(screen.getByText('vs last 30 days')).toBeInTheDocument();

    rerender(
      <Stat
        label="AI cost"
        value="$42"
        delta={{ value: 8, period: 'last month', upIsGood: false }}
      />,
    );
    expect(screen.getByText('+8%')).toHaveClass('text-danger');

    rerender(<Stat label="AI cost" value="$42" delta={{ value: 0, period: 'last month' }} />);
    expect(screen.getByText('0%')).toHaveClass('text-fg-muted');
  });
});
