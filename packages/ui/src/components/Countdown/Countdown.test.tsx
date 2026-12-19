import { act, render, screen } from '@testing-library/react';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { Countdown } from './Countdown';
import { formatClock } from './useCountdown';

const NOW = Date.parse('2026-12-12T10:00:00Z');

describe('Countdown', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    vi.setSystemTime(NOW);
  });
  afterEach(() => vi.useRealTimers());

  it('formats minutes and seconds, rounding up', () => {
    expect(formatClock(61_000)).toBe('1:01');
    expect(formatClock(400)).toBe('0:01');
    expect(formatClock(0)).toBe('0:00');
  });

  it('counts by the server clock, not a wrong browser clock', () => {
    // the browser is 5 minutes slow: the server says it is already 10:05
    render(
      <Countdown
        expiresAt="2026-12-12T10:10:00Z"
        serverNow="2026-12-12T10:05:00Z"
        onTimeUp={() => undefined}
      />,
    );
    expect(screen.getByRole('timer')).toHaveTextContent('Time left 5:00');
  });

  it('calls onTimeUp once when the time runs out', () => {
    const onTimeUp = vi.fn();
    render(<Countdown expiresAt="2026-12-12T10:00:03Z" onTimeUp={onTimeUp} />);
    act(() => vi.advanceTimersByTime(5_000));
    expect(onTimeUp).toHaveBeenCalledTimes(1);
    expect(screen.getByRole('timer')).toHaveTextContent('Time left 0:00');
  });
});
