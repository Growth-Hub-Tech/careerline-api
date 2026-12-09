// Shared by LineChart and BarChart (internal: not exported from the package)

export interface Datum {
  readonly label: string;
  /** Zero or more: these charts plot counts, tokens and money */
  readonly value: number;
}

const niceStep = (raw: number) => {
  if (raw <= 0) return 1;
  const power = 10 ** Math.floor(Math.log10(raw));
  const fraction = raw / power;
  const nice = fraction < 1.5 ? 1 : fraction < 3 ? 2 : fraction < 7 ? 5 : 10;
  return nice * power;
};

/** Round ticks from 0 that cover max, about `count` steps */
export const niceTicks = (max: number, count = 4): number[] => {
  const step = niceStep(max / count);
  const top = Math.max(step, Math.ceil(max / step) * step);
  const ticks: number[] = [];
  for (let tick = 0; tick <= top + step / 2; tick += step) ticks.push(Number(tick.toPrecision(12)));
  return ticks;
};

/** Axis ticks: in full under 10,000, compact (10K) on an axis that reaches it */
export const tickFormatter = (axisMax: number) => {
  const format = new Intl.NumberFormat(
    'en',
    axisMax >= 10_000 ? { notation: 'compact', maximumFractionDigits: 1 } : {},
  );
  return (value: number) => format.format(value);
};

export const defaultFormat = (value: number) => new Intl.NumberFormat('en').format(value);
