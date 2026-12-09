import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { LineChart } from './LineChart';

const data = [
  { label: '1 Dec', value: 1200 },
  { label: '2 Dec', value: 3400 },
  { label: '3 Dec', value: 2100 },
];

describe('LineChart', () => {
  it('names the chart and labels the last value', () => {
    render(<LineChart title="AI tokens per day" data={data} />);

    expect(
      screen.getByRole('group', { name: /AI tokens per day\. Use the left and right arrow keys/ }),
    ).toBeInTheDocument();
    expect(screen.getAllByText('2,100').length).toBeGreaterThan(0);
  });

  it('reads values out with the arrow keys', async () => {
    const user = userEvent.setup();
    render(
      <LineChart title="AI tokens per day" data={data} format={(value) => `${value} tokens`} />,
    );
    const chart = screen.getByRole('group', { name: /AI tokens per day/ });
    const readout = chart.querySelector('[aria-live="polite"]') as HTMLElement;

    await user.tab();
    expect(chart).toHaveFocus();
    expect(readout).toHaveTextContent('2100 tokens3 Dec');
    await user.keyboard('{ArrowLeft}');
    expect(readout).toHaveTextContent('3400 tokens2 Dec');
    await user.keyboard('{Home}');
    expect(readout).toHaveTextContent('1200 tokens1 Dec');
  });

  it('has every value in its table view', () => {
    render(<LineChart title="AI tokens per day" data={data} valueHeading="Tokens" />);

    const table = screen.getByRole('table', { name: 'AI tokens per day', hidden: true });
    expect(within(table).getAllByRole('row', { hidden: true })).toHaveLength(4);
    expect(
      within(table).getByRole('columnheader', { name: 'Tokens', hidden: true }),
    ).toBeInTheDocument();
  });

  it('says when there is nothing to plot', () => {
    render(<LineChart title="AI tokens per day" data={[]} />);

    expect(screen.getByText('No data for this period')).toBeInTheDocument();
  });
});
