import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Alert } from '@careerline/ui/Alert';
import { Button } from '@careerline/ui/Button';
import { Checkbox } from '@careerline/ui/Checkbox';
import { Dialog } from '@careerline/ui/Dialog';
import { QueryState } from '@careerline/ui/PageState';
import { TextField } from '@careerline/ui/TextField';
import { Textarea } from '@careerline/ui/Textarea';
import { describeError, formatDate } from '@careerline/shared';
import type { Accommodation, AccommodationDecision } from '@careerline/shared';
import { accommodationQueries, useDecideAccommodation } from '../../api/assessments';

const MAX_EXTRA_MINUTES = 120; // the API's limit

const REASONS: Record<Accommodation['reason_category'], string> = {
  disability: 'A disability or health condition',
  no_camera: 'No camera, or cannot use one',
  device_limitation: 'The device cannot meet a requirement',
  other: 'Something else',
};

const Decide = ({
  assessmentId,
  invitationId,
  onDone,
}: {
  assessmentId: number;
  invitationId: number;
  onDone: () => void;
}) => {
  const decide = useDecideAccommodation(assessmentId, invitationId);
  const [cameraWaived, setCameraWaived] = useState(false);
  const [fullscreenWaived, setFullscreenWaived] = useState(false);
  const [extraMinutes, setExtraMinutes] = useState('0');
  const [note, setNote] = useState('');
  const minutes = Number(extraMinutes);
  const minutesValid = Number.isInteger(minutes) && minutes >= 0 && minutes <= MAX_EXTRA_MINUTES;

  const send = (status: AccommodationDecision['status']) =>
    decide.mutate(
      {
        status,
        ...(status === 'granted'
          ? {
              granted_overrides: {
                camera_waived: cameraWaived,
                fullscreen_waived: fullscreenWaived,
                extra_minutes: minutes,
              },
            }
          : {}),
        response_note: note.trim() || null,
      },
      { onSuccess: onDone },
    );

  return (
    <div className="flex flex-col gap-3">
      <Checkbox
        label="Waive the camera check"
        checked={cameraWaived}
        onChange={(event) => setCameraWaived(event.target.checked)}
      />
      <Checkbox
        label="Waive fullscreen"
        checked={fullscreenWaived}
        onChange={(event) => setFullscreenWaived(event.target.checked)}
      />
      <TextField
        label="Extra minutes"
        type="number"
        min={0}
        max={MAX_EXTRA_MINUTES}
        value={extraMinutes}
        onChange={(event) => setExtraMinutes(event.target.value)}
        error={minutesValid ? undefined : `Enter 0 to ${MAX_EXTRA_MINUTES} minutes`}
      />
      <Textarea
        label="Note to the candidate (optional)"
        rows={2}
        maxLength={2000}
        value={note}
        onChange={(event) => setNote(event.target.value)}
      />
      {decide.isError && <Alert variant="error">{describeError(decide.error)}</Alert>}
      <div className="flex flex-wrap gap-3">
        <Button
          fullWidth={false}
          disabled={!minutesValid}
          isLoading={decide.isPending && decide.variables?.status === 'granted'}
          onClick={() => send('granted')}
        >
          Grant
        </Button>
        <Button
          fullWidth={false}
          variant="secondary"
          isLoading={decide.isPending && decide.variables?.status === 'declined'}
          onClick={() => send('declined')}
        >
          Decline
        </Button>
      </div>
    </div>
  );
};

interface AccommodationDialogProps {
  readonly assessmentId: number;
  readonly invitationId: number;
  readonly candidate: string;
  readonly open: boolean;
  readonly onClose: () => void;
}

// A candidate who cannot meet a monitoring requirement asks; the organisation decides before
// the attempt starts
export const AccommodationDialog = ({
  assessmentId,
  invitationId,
  candidate,
  open,
  onClose,
}: AccommodationDialogProps) => {
  const query = useQuery({ ...accommodationQueries.detail(invitationId), enabled: open });

  return (
    <Dialog open={open} onClose={onClose} title={`Accommodation for ${candidate}`}>
      <QueryState query={query} loadingTitle="Loading the request">
        {(accommodation) => (
          <div className="flex flex-col gap-4 text-[15px] text-slate-700">
            <p>
              {REASONS[accommodation.reason_category]} · asked{' '}
              {formatDate(accommodation.requested_at)}
            </p>
            {accommodation.note && (
              <blockquote className="border-l-4 border-slate-300 pl-3">
                {accommodation.note}
              </blockquote>
            )}
            {accommodation.status === 'requested' ? (
              <Decide assessmentId={assessmentId} invitationId={invitationId} onDone={onClose} />
            ) : (
              <p>
                {accommodation.status === 'granted' ? 'Granted' : 'Declined'}
                {accommodation.decided_at && ` ${formatDate(accommodation.decided_at)}`}.
                {accommodation.response_note && ` ${accommodation.response_note}`}
              </p>
            )}
          </div>
        )}
      </QueryState>
    </Dialog>
  );
};
