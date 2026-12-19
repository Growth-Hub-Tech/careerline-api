import { ChartTable } from '../../charts/ChartTable';
import { defaultFormat, type Datum } from '../../charts/scale';

interface BarChartProps {
  /** What is compared, for example "AI requests by feature"; names the chart and its table */
  readonly title: string;
  /** In display order: sort it (usually largest first) before passing it in */
  readonly data: readonly Datum[];
  readonly format?: (value: number) => string;
  readonly labelHeading?: string;
  readonly valueHeading?: string;
}

// Horizontal bars for comparing categories: one hue, 16px bars grown from one baseline with a
// 4px rounded end, the value at each tip, and a table view
export const BarChart = ({
  title,
  data,
  format = defaultFormat,
  labelHeading = 'Category',
  valueHeading = 'Value',
}: BarChartProps) => {
  if (data.length === 0) {
    return (
      <div className="flex h-40 items-center justify-center rounded-card border border-dashed border-line text-caption text-fg-muted">
        No data for this period
      </div>
    );
  }

  const max = Math.max(...data.map((datum) => datum.value), 0);

  return (
    <figure className="m-0">
      <ul aria-label={title} className="flex flex-col gap-2">
        {data.map((datum, index) => {
          const share = max === 0 ? 0 : (datum.value / max) * 100;
          return (
            <li
              key={`${index}-${datum.label}`}
              className="group grid grid-cols-[minmax(0,34%)_1fr] items-center gap-3 text-caption"
            >
              <span className="truncate text-fg-muted" title={datum.label}>
                {datum.label}
              </span>
              <span className="flex min-w-0 items-center gap-2">
                <span className="flex h-4 min-w-0 flex-1 items-center border-l border-chart-grid">
                  {share > 0 && (
                    <span
                      aria-hidden="true"
                      data-testid="bar"
                      className="block h-4 rounded-r-[4px] bg-chart-series transition-opacity group-hover:opacity-80"
                      style={{ width: `${share}%` }}
                    />
                  )}
                </span>
                <span className="w-16 shrink-0 text-right font-medium text-fg tabular-nums">
                  {format(datum.value)}
                </span>
              </span>
            </li>
          );
        })}
      </ul>
      <ChartTable
        caption={title}
        labelHeading={labelHeading}
        valueHeading={valueHeading}
        data={data}
        format={format}
      />
    </figure>
  );
};
