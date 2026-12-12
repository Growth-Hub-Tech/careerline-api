import { formatClock, useCountdown } from './useCountdown';

interface CountdownProps {
  readonly expiresAt: string;
  readonly serverNow?: string | null;
  readonly onTimeUp: () => void;
  /** Turns red with this many seconds left. */
  readonly warnBelowSeconds?: number;
}

/** "Time left m:ss", corrected by the server's clock. */
export const Countdown = ({
  expiresAt,
  serverNow,
  onTimeUp,
  warnBelowSeconds = 120,
}: CountdownProps) => {
  const left = useCountdown(expiresAt, serverNow, onTimeUp);
  const warn = left < warnBelowSeconds * 1000;

  return (
    <p
      role="timer"
      className={`rounded-lg px-3 py-1.5 text-[15px] font-semibold tabular-nums ${
        warn ? 'bg-red-50 text-red-700' : 'bg-slate-100 text-slate-700'
      }`}
      aria-live={warn ? 'polite' : 'off'}
    >
      Time left {formatClock(left)}
    </p>
  );
};
