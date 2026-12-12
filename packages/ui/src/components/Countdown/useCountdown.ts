import { useEffect, useRef, useState } from 'react';

const msLeft = (expiresAt: string, skew: number) =>
  Math.max(0, Date.parse(expiresAt) - (Date.now() + skew));

// How far this browser's clock is behind the server's, from the server_now of a response
const skewOf = (serverNow?: string | null) => (serverNow ? Date.parse(serverNow) - Date.now() : 0);

/** m:ss, rounded up so the last second shows 0:01, not 0:00. */
export const formatClock = (milliseconds: number) => {
  const seconds = Math.ceil(milliseconds / 1000);
  return `${Math.floor(seconds / 60)}:${String(seconds % 60).padStart(2, '0')}`;
};

/**
 * The milliseconds left until expiresAt by the server's clock: serverNow (the server_now of the
 * response that carried expiresAt) corrects a browser clock that is wrong. Calls onTimeUp once
 * when it reaches 0; the server alone decides that the time is up, so the caller asks it again.
 */
export const useCountdown = (
  expiresAt: string,
  serverNow: string | null | undefined,
  onTimeUp: () => void,
) => {
  const [left, setLeft] = useState(() => msLeft(expiresAt, skewOf(serverNow)));
  const timeUp = useRef(onTimeUp);

  useEffect(() => {
    timeUp.current = onTimeUp;
  }, [onTimeUp]);

  useEffect(() => {
    const skew = skewOf(serverNow);
    let reported = false;
    const timer = window.setInterval(() => {
      const next = msLeft(expiresAt, skew);
      setLeft(next);
      if (next === 0 && !reported) {
        reported = true;
        window.clearInterval(timer);
        timeUp.current();
      }
    }, 1000);
    return () => window.clearInterval(timer);
  }, [expiresAt, serverNow]);

  return left;
};
