import { render, screen, within } from '@testing-library/react';
import { BarChart } from './BarChart';

const data = [
  { label: 'Question generation', value: 80 },
  { label: 'Result explanation', value: 20 },
  { label: 'Candidate summary', value: 0 },
];

describe('BarChart', () => {
  it('draws bars in proportion to the largest, with the value at each tip', () => {
    render(<BarChart title="AI requests by feature" data={data} />);

    const list = screen.getByRole('list', { name: 'AI requests by feature' });
    const rows = within(list).getAllByRole('listitem');
    expect(rows).toHaveLength(3);
    expect(rows[0]).toHaveTextContent('Question generation80');

    const bars = screen.getAllByTestId('bar');
    expect(bars).toHaveLength(2);
    expect(bars[0]).toHaveStyle({ width: '100%' });
    expect(bars[1]).toHaveStyle({ width: '25%' });
  });

  it('has a table view and an empty state', () => {
    const { rerender } = render(<BarChart title="AI requests by feature" data={data} />);
    expect(
      screen.getByRole('table', { name: 'AI requests by feature', hidden: true }),
    ).toBeInTheDocument();

    rerender(<BarChart title="AI requests by feature" data={[]} />);
    expect(screen.getByText('No data for this period')).toBeInTheDocument();
  });
});
