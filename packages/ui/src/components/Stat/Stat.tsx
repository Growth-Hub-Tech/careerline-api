import type { ReactNode } from 'react';

export interface StatDelta {
  /** The change, for example 12.5 for +12.5% */
  readonly value: number;
  /** What it compares with, for example "last 30 days" */
  readonly period: string;
  /** Whether a rise is good news (false for cost or failures) */
  readonly upIsGood?: boolean;
  readonly format?: (value: number) => string;
}

interface StatProps {
  /** Sentence case, no trailing colon */
  readonly label: string;
  readonly value: ReactNode;
  readonly hint?: ReactNode;
  readonly delta?: StatDelta;
  readonly className?: string;
}

const percent = (value: number) =>
  `${new Intl.NumberFormat('en', { signDisplay: 'exceptZero', maximumFractionDigits: 1 }).format(value)}%`;

const toneOf = ({ value, upIsGood = true }: StatDelta) => {
  if (value === 0) return 'text-fg-muted';
  return value > 0 === upIsGood ? 'text-success' : 'text-danger';
};

// A KPI tile. The delta's sign and words carry the meaning; the colour only repeats it
export const Stat = ({ label, value, hint, delta, className = '' }: StatProps) => (
  <div
    className={`flex flex-col gap-1 rounded-card border border-line bg-surface p-4 ${className}`}
  >
    <p className="text-[13px] text-fg-muted">{label}</p>
    <p className="text-[28px] leading-tight font-semibold text-fg">{value}</p>
    {delta && (
      <p className="text-[13px] text-fg-muted">
        <span className={`font-medium ${toneOf(delta)}`}>
          {(delta.format ?? percent)(delta.value)}
        </span>{' '}
        <span>vs {delta.period}</span>
      </p>
    )}
    {hint && <p className="text-[13px] text-fg-muted">{hint}</p>}
  </div>
);
