import { useCallback, useEffect, useRef, useState } from 'react';
import { captureException } from '@sentry/react';
import { ApiError } from '@careerline/shared';
import type {
  IntegrityDecision,
  IntegrityEvent,
  IntegrityEventType,
  MonitoringPolicy,
} from '@careerline/shared';
import { sendIntegrityEvents } from '../api/assessments';
import { browserMeta, fullscreenSupported, monitoredEvents } from './policy';

const MAX_BATCH = 20; // the API's limit per call
const FLUSH_DELAY_MS = 1500; // groups a burst (a tab switch fires several events) into one call
const RETRY_DELAY_MS = 10_000; // after a dropped connection or a rate limit
const BLUR_SETTLE_MS = 300; // a tab switch blurs first, then hides: count it once, as hidden
const SEEN_KEY = 'careerline.integrity.seen';

// Attempts this page already opened, so a remount (or React's development double mount) is not
// taken for an interruption; a reload or a reopened tab is
const openedThisPage = new Set<string>();

const wasOpenedBefore = (attemptKey: string) => {
  const seen = new Set<string>(JSON.parse(localStorage.getItem(SEEN_KEY) ?? '[]') as string[]);
  const before = seen.has(attemptKey) && !openedThisPage.has(attemptKey);
  openedThisPage.add(attemptKey);
  seen.add(attemptKey);
  localStorage.setItem(SEEN_KEY, JSON.stringify([...seen]));
  return before;
};

const meta = () =>
  browserMeta(navigator.userAgent, {
    width: window.innerWidth,
    height: window.innerHeight,
    fullscreenSupported: fullscreenSupported(),
  });

interface MonitorOptions {
  readonly policy: MonitoringPolicy;
  /** The attempt's POST .../integrity-events path; also names the attempt for interruptions. */
  readonly eventsPath: string;
  /** Recorded first, such as the camera check passed before the start. */
  readonly initialEvents?: readonly IntegrityEventType[];
}

export interface IntegrityMonitorState {
  /** The server's latest warning, until dismissed. The server decides; the browser never does. */
  readonly warning: string | null;
  readonly dismissWarning: () => void;
  /** Fullscreen is required and the page has left it. */
  readonly outOfFullscreen: boolean;
}

/** Records what the policy monitors (tab and window switches, fullscreen exits, clipboard use,
 * interruptions) and reports it in batches. Evidence for review, never proof. */
export const useIntegrityMonitor = ({
  policy,
  eventsPath,
  initialEvents = [],
}: MonitorOptions): IntegrityMonitorState => {
  const [warning, setWarning] = useState<string | null>(null);
  const [outOfFullscreen, setOutOfFullscreen] = useState(false);
  const queue = useRef<IntegrityEvent[]>([]);
  const sending = useRef(false);
  const ended = useRef(false);
  const timer = useRef<ReturnType<typeof setTimeout>>(undefined);
  // the attempt's state (and so this object) is replaced after every saved answer
  const policyRef = useRef(policy);
  policyRef.current = policy;
  const initial = useRef<readonly IntegrityEventType[] | null>(initialEvents);
  const fullscreenRequired = policy.fullscreen === 'required';

  const flush = useCallback(
    async (keepalive: boolean) => {
      clearTimeout(timer.current);
      if (sending.current || ended.current || queue.current.length === 0) return;
      const events = queue.current.splice(0, MAX_BATCH);
      sending.current = true;
      let retryIn: number | null = queue.current.length > 0 ? FLUSH_DELAY_MS : null;
      try {
        const decision: IntegrityDecision = await sendIntegrityEvents(
          eventsPath,
          { events, meta: meta() },
          keepalive,
        );
        if (decision.warning && decision.message) setWarning(decision.message);
      } catch (error) {
        if (error instanceof ApiError && error.code === 'attempt_not_in_progress') {
          // submitted or timed out: there is nothing left to record
          ended.current = true;
          queue.current = [];
        } else if (error instanceof ApiError && (error.isNetwork || error.status === 429)) {
          queue.current.unshift(...events);
          retryIn = RETRY_DELAY_MS;
        } else {
          captureException(error, { tags: { feature: 'integrity_monitor' } });
        }
      } finally {
        sending.current = false;
      }
      if (retryIn !== null && !keepalive) {
        timer.current = setTimeout(() => void flush(false), retryIn);
      }
    },
    [eventsPath],
  );

  const record = useCallback(
    (type: IntegrityEventType, now = false) => {
      if (!monitoredEvents(policyRef.current).has(type) || ended.current) return;
      queue.current.push({ type, client_ts: new Date().toISOString() });
      if (now) {
        void flush(true);
        return;
      }
      clearTimeout(timer.current);
      timer.current = setTimeout(() => void flush(false), FLUSH_DELAY_MS);
    },
    [flush],
  );

  useEffect(() => {
    if (wasOpenedBefore(eventsPath)) record('interruption');
    initial.current?.forEach((type) => record(type));
    initial.current = null;

    const onVisibility = () => {
      // hidden pages may be closed: send at once, outliving the page
      if (document.visibilityState === 'hidden') record('visibility_hidden', true);
    };
    let blurTimer: ReturnType<typeof setTimeout> | undefined;
    const onBlur = () => {
      clearTimeout(blurTimer);
      blurTimer = setTimeout(() => {
        if (document.visibilityState === 'visible' && !document.hasFocus()) record('window_blur');
      }, BLUR_SETTLE_MS);
    };
    const onFullscreen = () => {
      const inside = document.fullscreenElement !== null;
      if (!inside) record('fullscreen_exit');
      setOutOfFullscreen(fullscreenRequired && !inside);
    };
    const onCopy = () => record('copy');
    const onPaste = () => record('paste');
    const onCut = () => record('cut');
    const onPageHide = () => void flush(true);

    if (fullscreenRequired && fullscreenSupported() && document.fullscreenElement === null) {
      setOutOfFullscreen(true);
    }
    document.addEventListener('visibilitychange', onVisibility);
    window.addEventListener('blur', onBlur);
    document.addEventListener('fullscreenchange', onFullscreen);
    document.addEventListener('copy', onCopy);
    document.addEventListener('paste', onPaste);
    document.addEventListener('cut', onCut);
    window.addEventListener('pagehide', onPageHide);
    return () => {
      clearTimeout(blurTimer);
      document.removeEventListener('visibilitychange', onVisibility);
      window.removeEventListener('blur', onBlur);
      document.removeEventListener('fullscreenchange', onFullscreen);
      document.removeEventListener('copy', onCopy);
      document.removeEventListener('paste', onPaste);
      document.removeEventListener('cut', onCut);
      window.removeEventListener('pagehide', onPageHide);
      void flush(true);
    };
  }, [eventsPath, fullscreenRequired, record, flush]);

  return {
    warning,
    dismissWarning: () => setWarning(null),
    outOfFullscreen,
  };
};
