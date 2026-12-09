import { useState, type KeyboardEvent, type PointerEvent } from 'react';
import { ChartTable } from '../../charts/ChartTable';
import { defaultFormat, niceTicks, tickFormatter, type Datum } from '../../charts/scale';
import { useWidth } from '../../charts/useWidth';

export type { Datum as ChartDatum } from '../../charts/scale';

interface LineChartProps {
  /** What is plotted, for example "AI tokens per day"; names the chart and its table */
  readonly title: string;
  /** In order along the x axis (usually dates, already formatted as labels) */
  readonly data: readonly Datum[];
  readonly format?: (value: number) => string;
  readonly labelHeading?: string;
  readonly valueHeading?: string;
  readonly height?: number;
}

const MARGIN = { top: 12, bottom: 28 } as const;
const CHAR = 7; // about one 12px character, for sizing the axis gutters
const MAX_X_LABELS = 6;

// One series over time: 2px line, a 10% wash, an end dot with its value, a crosshair readout on
// hover and with the arrow keys, and a table view. Plot one measure per chart (never two axes).
export const LineChart = ({
  title,
  data,
  format = defaultFormat,
  labelHeading = 'Date',
  valueHeading = 'Value',
  height = 220,
}: LineChartProps) => {
  const [width, measure] = useWidth();
  const [active, setActive] = useState<number | null>(null);

  if (data.length === 0) {
    return (
      <div className="flex h-40 items-center justify-center rounded-card border border-dashed border-line text-[13px] text-fg-muted">
        No data for this period
      </div>
    );
  }

  const ticks = niceTicks(Math.max(...data.map((datum) => datum.value)));
  const top = ticks.at(-1) ?? 1;
  const tick = tickFormatter(top);
  const last = data.length - 1;
  const lastValue = format(data[last]?.value ?? 0);
  const left = Math.max(...ticks.map((value) => tick(value).length)) * CHAR + 12;
  const right = lastValue.length * CHAR + 16;
  const plotWidth = Math.max(width - left - right, 40);
  const plotHeight = height - MARGIN.top - MARGIN.bottom;

  const x = (index: number) => left + (last === 0 ? plotWidth / 2 : (index * plotWidth) / last);
  const y = (value: number) => MARGIN.top + plotHeight - (value / top) * plotHeight;
  const baseline = y(0);
  const points = data.map((datum, index) => `${x(index)},${y(datum.value)}`);
  const line = `M${points.join('L')}`;
  const area = `${line}L${x(last)},${baseline}L${x(0)},${baseline}Z`;
  const labelEvery = Math.ceil(data.length / MAX_X_LABELS);
  const current = active === null ? undefined : data[active];

  const onPointerMove = (event: PointerEvent<SVGSVGElement>) => {
    const box = event.currentTarget.getBoundingClientRect();
    if (box.width === 0) return;
    const at = ((event.clientX - box.left) * width) / box.width;
    const index = last === 0 ? 0 : Math.round(((at - left) / plotWidth) * last);
    setActive(Math.min(Math.max(index, 0), last));
  };

  const onKeyDown = (event: KeyboardEvent<HTMLDivElement>) => {
    const from = active ?? last;
    const moves: Record<string, number> = {
      ArrowRight: Math.min(from + 1, last),
      ArrowLeft: Math.max(from - 1, 0),
      Home: 0,
      End: last,
    };
    const next = moves[event.key];
    if (next === undefined) return;
    event.preventDefault();
    setActive(next);
  };

  return (
    <figure className="m-0">
      <div
        ref={measure}
        role="group"
        tabIndex={0}
        aria-label={`${title}. Use the left and right arrow keys to read each value.`}
        onKeyDown={onKeyDown}
        onFocus={() => setActive((value) => value ?? last)}
        onBlur={() => setActive(null)}
        className="focus-ring relative rounded-lg"
      >
        <svg
          width={width}
          height={height}
          viewBox={`0 0 ${width} ${height}`}
          aria-hidden="true"
          className="block max-w-full overflow-visible"
          onPointerMove={onPointerMove}
          onPointerLeave={() => setActive(null)}
        >
          {ticks.map((value) => (
            <g key={value}>
              <line
                x1={left}
                x2={left + plotWidth}
                y1={y(value)}
                y2={y(value)}
                className="stroke-chart-grid"
                strokeWidth={1}
              />
              <text
                x={left - 8}
                y={y(value)}
                dy="0.32em"
                textAnchor="end"
                className="fill-fg-muted text-[11px] tabular-nums"
              >
                {tick(value)}
              </text>
            </g>
          ))}
          {data.map(
            (datum, index) =>
              index % labelEvery === 0 && (
                <text
                  key={`${index}-${datum.label}`}
                  x={x(index)}
                  y={height - 8}
                  textAnchor={index === 0 && last > 0 ? 'start' : 'middle'}
                  className="fill-fg-muted text-[11px]"
                >
                  {datum.label}
                </text>
              ),
          )}
          <path d={area} className="fill-chart-series" fillOpacity={0.1} />
          <path
            d={line}
            fill="none"
            className="stroke-chart-series"
            strokeWidth={2}
            strokeLinejoin="round"
            strokeLinecap="round"
          />
          <circle
            cx={x(last)}
            cy={y(data[last]?.value ?? 0)}
            r={4}
            className="fill-chart-series stroke-surface"
            strokeWidth={2}
          />
          <text
            x={x(last) + 10}
            y={y(data[last]?.value ?? 0)}
            dy="0.32em"
            className="fill-fg text-[12px] font-medium"
          >
            {lastValue}
          </text>
          {active !== null && current && (
            <g>
              <line
                x1={x(active)}
                x2={x(active)}
                y1={MARGIN.top}
                y2={baseline}
                className="stroke-fg-muted"
                strokeWidth={1}
              />
              <circle
                cx={x(active)}
                cy={y(current.value)}
                r={5}
                className="fill-chart-series stroke-surface"
                strokeWidth={2}
              />
            </g>
          )}
        </svg>
        <div
          aria-live="polite"
          className={`pointer-events-none absolute top-0 -translate-x-1/2 rounded-lg border border-line bg-surface-raised px-2.5 py-1.5 text-[12px] shadow-popover ${
            current ? '' : 'sr-only'
          }`}
          style={
            current && active !== null
              ? { left: Math.min(Math.max(x(active), 60), width - 60) }
              : undefined
          }
        >
          {current && (
            <>
              <span className="block text-[13px] font-semibold text-fg">
                {format(current.value)}
              </span>
              <span className="block text-fg-muted">{current.label}</span>
            </>
          )}
        </div>
      </div>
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
