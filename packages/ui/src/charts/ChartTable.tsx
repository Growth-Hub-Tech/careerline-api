import type { Datum } from './scale';

interface ChartTableProps {
  readonly caption: string;
  readonly labelHeading: string;
  readonly valueHeading: string;
  readonly data: readonly Datum[];
  readonly format: (value: number) => string;
}

// Every value a chart draws is also readable here, without hovering
export const ChartTable = ({
  caption,
  labelHeading,
  valueHeading,
  data,
  format,
}: ChartTableProps) => (
  <details className="mt-2 text-caption">
    <summary className="focus-ring w-fit cursor-pointer rounded text-fg-muted hover:text-fg">
      Show as table
    </summary>
    <table className="mt-2 w-full border-collapse text-left">
      <caption className="sr-only">{caption}</caption>
      <thead>
        <tr className="border-b border-line text-fg-muted">
          <th scope="col" className="py-1.5 pr-4 font-medium">
            {labelHeading}
          </th>
          <th scope="col" className="py-1.5 text-right font-medium">
            {valueHeading}
          </th>
        </tr>
      </thead>
      <tbody>
        {data.map((datum, index) => (
          <tr key={`${index}-${datum.label}`} className="border-b border-line last:border-0">
            <th scope="row" className="py-1.5 pr-4 font-normal text-fg">
              {datum.label}
            </th>
            <td className="py-1.5 text-right text-fg tabular-nums">{format(datum.value)}</td>
          </tr>
        ))}
      </tbody>
    </table>
  </details>
);
