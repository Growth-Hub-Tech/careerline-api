import type { IntegrityEventType, IntegrityMeta, MonitoringPolicy } from '@careerline/shared';

/** The events an attempt accepts: the API refuses a batch holding any other (422
 * event_not_monitored). Mirrors `accepted()` in app/assessments/integrity.py. */
export const monitoredEvents = (policy: MonitoringPolicy): ReadonlySet<IntegrityEventType> => {
  const events = new Set<IntegrityEventType>([
    'interruption',
    'camera_check_passed',
    'fullscreen_exit',
  ]);
  if (policy.track_visibility ?? true) {
    events.add('visibility_hidden');
    events.add('window_blur');
  }
  if (policy.track_clipboard ?? true) {
    events.add('copy');
    events.add('paste');
    events.add('cut');
  }
  if (policy.camera_check === 'required') events.add('camera_unavailable');
  return events;
};

const BROWSERS: readonly (readonly [string, RegExp])[] = [
  ['Edge', /Edg(?:e|A|iOS)?\/(\d+)/],
  ['Opera', /OPR\/(\d+)/],
  ['Samsung Internet', /SamsungBrowser\/(\d+)/],
  ['Firefox', /(?:Firefox|FxiOS)\/(\d+)/],
  ['Chrome', /(?:Chrome|CriOS)\/(\d+)/],
  ['Safari', /Version\/(\d+).*Safari/],
];

const SYSTEMS: readonly (readonly [string, RegExp])[] = [
  ['iOS', /iPhone|iPad|iPod/],
  ['Android', /Android/],
  ['ChromeOS', /CrOS/],
  ['Windows', /Windows/],
  ['macOS', /Mac OS X|Macintosh/],
  ['Linux', /Linux/],
];

interface Screen {
  readonly width: number;
  readonly height: number;
  readonly fullscreenSupported: boolean;
}

/** The only browser details sent: family, major version, OS family, device type and screen
 * size. No fingerprinting (no plugins, fonts, hardware or exact user agent). */
export const browserMeta = (userAgent: string, screen: Screen): IntegrityMeta => {
  const browser = BROWSERS.find(([, pattern]) => pattern.test(userAgent));
  const os = SYSTEMS.find(([, pattern]) => pattern.test(userAgent));
  const device = /iPad|Tablet/.test(userAgent)
    ? 'tablet'
    : /Mobi|iPhone|Android/.test(userAgent)
      ? 'mobile'
      : 'desktop';
  return {
    browser: browser?.[0] ?? null,
    browser_version: browser ? (userAgent.match(browser[1])?.[1] ?? null) : null,
    os: os?.[0] ?? null,
    device_type: device,
    viewport_width: Math.round(screen.width),
    viewport_height: Math.round(screen.height),
    fullscreen_supported: screen.fullscreenSupported,
  };
};

export const fullscreenSupported = () =>
  typeof document !== 'undefined' && document.fullscreenEnabled;

/** Asks for fullscreen; false where the browser does not support it or the person refused. */
export const enterFullscreen = async () => {
  if (!fullscreenSupported()) return false;
  try {
    await document.documentElement.requestFullscreen();
    return true;
  } catch {
    // refused (no user gesture, or the person said no): the screen says so and only logs
    return false;
  }
};
