import { useId, useState } from 'react';
import { Alert } from '@careerline/ui/Alert';
import { Button } from '@careerline/ui/Button';
import { Select } from '@careerline/ui/Select';
import { Textarea } from '@careerline/ui/Textarea';
import { describeError } from '@careerline/shared';
import type { Accommodation, AccommodationRequest, MonitoringPolicy } from '@careerline/shared';
import { useRequestAccommodation } from '../api/assessments';
import { fullscreenSupported } from './policy';

const REASONS: Record<AccommodationRequest['reason_category'], string> = {
  disability: 'A disability or health condition',
  no_camera: 'I have no camera, or cannot use one',
  device_limitation: 'My device cannot meet a requirement',
  other: 'Something else',
};

const DECISIONS: Record<Accommodation['status'], string> = {
  requested: 'You asked for an accommodation. The organisation has not decided yet.',
  granted: 'The organisation granted your accommodation. The requirements above include it.',
  declined: 'The organisation declined your accommodation.',
};

// Checks a camera works, then stops it at once: nothing is shown, captured, recorded or sent
const checkCamera = async () => {
  const stream = await navigator.mediaDevices.getUserMedia({ video: true, audio: false });
  stream.getTracks().forEach((track) => track.stop());
};

const AccommodationForm = ({ token }: { token: string }) => {
  const request = useRequestAccommodation(token);
  const [reason, setReason] = useState<AccommodationRequest['reason_category']>('no_camera');
  const [note, setNote] = useState('');

  return (
    <form
      className="flex flex-col gap-3"
      onSubmit={(event) => {
        event.preventDefault();
        request.mutate({ reason_category: reason, note: note.trim() || null });
      }}
    >
      <Select
        label="Why can you not meet a requirement?"
        options={Object.entries(REASONS).map(([value, label]) => ({ value, label }))}
        value={reason}
        onChange={(event) => setReason(event.target.value as typeof reason)}
      />
      <Textarea
        label="What would help? (optional)"
        hint="For example: no camera check, no fullscreen, or more time. Share only what is needed."
        rows={3}
        maxLength={2000}
        value={note}
        onChange={(event) => setNote(event.target.value)}
      />
      {request.isError && <Alert variant="error">{describeError(request.error)}</Alert>}
      <Button type="submit" variant="secondary" fullWidth={false} isLoading={request.isPending}>
        Ask for an accommodation
      </Button>
    </form>
  );
};

interface MonitoringChecksProps {
  readonly token: string;
  readonly policy: MonitoringPolicy;
  readonly accommodation: Accommodation | null | undefined;
  readonly cameraPassed: boolean;
  readonly onCameraPassed: () => void;
}

// Before an organisation assessment: what is recorded and required, the camera check, and an
// accommodation for anyone who cannot meet a requirement
export const MonitoringChecks = ({
  token,
  policy,
  accommodation,
  cameraPassed,
  onCameraPassed,
}: MonitoringChecksProps) => {
  const headingId = useId();
  const [asking, setAsking] = useState(false);
  const [checking, setChecking] = useState(false);
  const [cameraError, setCameraError] = useState<string | null>(null);
  const cameraRequired = policy.camera_check === 'required';
  const fullscreenRequired = policy.fullscreen === 'required';

  const runCameraCheck = async () => {
    setChecking(true);
    setCameraError(null);
    try {
      await checkCamera();
      onCameraPassed();
    } catch (error) {
      setCameraError(
        error instanceof DOMException && error.name === 'NotAllowedError'
          ? 'Your browser did not allow the camera. Allow it in the site settings and try again.'
          : 'No working camera was found.',
      );
    } finally {
      setChecking(false);
    }
  };

  return (
    <section aria-labelledby={headingId} className="flex flex-col gap-4 rounded-xl border p-5">
      <h2 id={headingId} className="text-[20px] font-semibold text-slate-800">
        Monitoring requirements
      </h2>
      <ul className="flex list-disc flex-col gap-2 pl-5 text-[15px] text-slate-700">
        {cameraRequired && (
          <li>
            A camera check before you start. It only confirms a camera works: nothing is recorded or
            sent, and the microphone is never used.
          </li>
        )}
        {fullscreenRequired &&
          (fullscreenSupported() ? (
            <li>The assessment opens in fullscreen. Leaving fullscreen is recorded.</li>
          ) : (
            <li>
              Fullscreen is asked for, but this browser cannot provide it, so it is not required.
            </li>
          ))}
        <li>
          Monitoring is evidence for a person at the organisation to review, never proof on its own.
          A browser cannot see other devices, screenshots or other programs.
        </li>
      </ul>

      {cameraRequired &&
        (cameraPassed ? (
          <Alert variant="success">Your camera works. It is switched off again.</Alert>
        ) : (
          <div className="flex flex-col items-start gap-3">
            <Button
              variant="secondary"
              fullWidth={false}
              isLoading={checking}
              onClick={() => void runCameraCheck()}
            >
              Check my camera
            </Button>
            {cameraError && (
              <Alert variant="warning">
                {cameraError} If you cannot use a camera, ask for an accommodation below.
              </Alert>
            )}
          </div>
        ))}

      {accommodation ? (
        <Alert variant={accommodation.status === 'declined' ? 'warning' : 'info'}>
          {DECISIONS[accommodation.status]}
          {accommodation.response_note && <> Their note: {accommodation.response_note}</>}
        </Alert>
      ) : asking ? (
        <AccommodationForm token={token} />
      ) : (
        <button
          type="button"
          className="self-start text-[15px] font-medium text-indigo-700 underline focus-ring"
          onClick={() => setAsking(true)}
        >
          Cannot meet a requirement? Ask for an accommodation
        </button>
      )}
    </section>
  );
};
