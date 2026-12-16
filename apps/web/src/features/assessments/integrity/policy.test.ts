import type { MonitoringPolicy } from '@careerline/shared';
import { browserMeta, monitoredEvents } from './policy';

const CHROME_MAC =
  'Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36';
const SAFARI_IPHONE =
  'Mozilla/5.0 (iPhone; CPU iPhone OS 18_1 like Mac OS X) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/18.1 Mobile/15E148 Safari/604.1';
const EDGE_WINDOWS =
  'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/131.0.0.0 Safari/537.36 Edg/131.0.0.0';

const screen = { width: 1280.4, height: 720, fullscreenSupported: true };

describe('browserMeta', () => {
  it('keeps the browser family, major version, OS and device only', () => {
    expect(browserMeta(CHROME_MAC, screen)).toEqual({
      browser: 'Chrome',
      browser_version: '131',
      os: 'macOS',
      device_type: 'desktop',
      viewport_width: 1280,
      viewport_height: 720,
      fullscreen_supported: true,
    });
  });

  it('tells Edge from Chrome and Safari on a phone from macOS', () => {
    expect(browserMeta(EDGE_WINDOWS, screen)).toMatchObject({ browser: 'Edge', os: 'Windows' });
    expect(browserMeta(SAFARI_IPHONE, screen)).toMatchObject({
      browser: 'Safari',
      browser_version: '18',
      os: 'iOS',
      device_type: 'mobile',
    });
  });

  it('leaves an unknown browser out rather than guessing', () => {
    expect(browserMeta('curl/8.0', screen)).toMatchObject({ browser: null, os: null });
  });
});

describe('monitoredEvents', () => {
  const policy: MonitoringPolicy = {
    consent_required: true,
    camera_check: 'off',
    fullscreen: 'off',
    track_visibility: false,
    track_clipboard: false,
  };

  it('always accepts interruptions, the camera check and fullscreen exits', () => {
    expect([...monitoredEvents(policy)].sort()).toEqual([
      'camera_check_passed',
      'fullscreen_exit',
      'interruption',
    ]);
  });

  it('adds only what the policy tracks', () => {
    const events = monitoredEvents({ ...policy, track_clipboard: true, camera_check: 'required' });
    expect(events.has('paste')).toBe(true);
    expect(events.has('camera_unavailable')).toBe(true);
    expect(events.has('visibility_hidden')).toBe(false);
  });
});
