import { Alert } from '@careerline/ui/Alert';
import { Button } from '@careerline/ui/Button';
import type { IntegrityEventType, MonitoringPolicy } from '@careerline/shared';
import { enterFullscreen } from './policy';
import { useIntegrityMonitor } from './useIntegrityMonitor';

interface IntegrityMonitorProps {
  readonly policy: MonitoringPolicy;
  readonly eventsPath: string;
  readonly initialEvents?: readonly IntegrityEventType[];
}

const recordedOf = (policy: MonitoringPolicy) => [
  ...((policy.track_visibility ?? true) ? ['switching tabs or windows'] : []),
  'leaving fullscreen',
  ...((policy.track_clipboard ?? true) ? ['copying and pasting'] : []),
  'interruptions',
];

// Runs while an attempt is in progress: a short notice, the server's warnings and, when
// fullscreen is required, a way back into it
export const IntegrityMonitor = ({ policy, eventsPath, initialEvents }: IntegrityMonitorProps) => {
  const { warning, dismissWarning, outOfFullscreen } = useIntegrityMonitor({
    policy,
    eventsPath,
    initialEvents,
  });

  return (
    <div className="flex flex-col gap-3">
      <p className="text-caption text-slate-600">
        Monitoring is on. Recorded for review: {recordedOf(policy).join(', ')}.
      </p>
      {warning && (
        <Alert variant="warning" title="Please stay on the assessment" onDismiss={dismissWarning}>
          {warning}
        </Alert>
      )}
      {outOfFullscreen && (
        <Alert variant="warning" title="This assessment runs in fullscreen">
          <span className="flex flex-col items-start gap-2">
            Leaving fullscreen is recorded.
            <Button fullWidth={false} variant="secondary" onClick={() => void enterFullscreen()}>
              Return to fullscreen
            </Button>
          </span>
        </Alert>
      )}
    </div>
  );
};
