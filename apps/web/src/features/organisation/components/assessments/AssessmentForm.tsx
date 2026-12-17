import { useId, useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Controller, useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { Alert } from '@careerline/ui/Alert';
import { Button } from '@careerline/ui/Button';
import { Checkbox } from '@careerline/ui/Checkbox';
import { Select } from '@careerline/ui/Select';
import { TextField } from '@careerline/ui/TextField';
import { Textarea } from '@careerline/ui/Textarea';
import { describeError } from '@careerline/shared';
import {
  assessmentFormSchema,
  type AssessmentFormData,
  type AssessmentFormValues,
} from '@careerline/validation';
import { catalogQueries } from '../../../../lib/api/queries';
import { LEVEL_LABELS } from '../../../../lib/tests/catalog';
import { ASSESSMENT_TYPES, QUESTION_FORMATS, THRESHOLD_ACTIONS } from '../../lib/assessments';

const options = (labels: Record<string, string>) =>
  Object.entries(labels).map(([value, label]) => ({ value, label }));

interface AssessmentFormProps {
  readonly defaultValues: AssessmentFormValues;
  readonly submitLabel: string;
  readonly onSubmit: (values: AssessmentFormData) => Promise<unknown>;
  readonly onCancel?: () => void;
}

// Everything the AI needs to write an assessment: what it covers, how hard, how long and when
export const AssessmentForm = ({
  defaultValues,
  submitLabel,
  onSubmit,
  onCancel,
}: AssessmentFormProps) => {
  const skillsId = useId();
  const skills = useQuery(catalogQueries.skills());
  const [filter, setFilter] = useState('');
  const [error, setError] = useState<unknown>();

  const {
    register,
    control,
    handleSubmit,
    formState: { errors, isSubmitting },
  } = useForm<AssessmentFormValues, unknown, AssessmentFormData>({
    resolver: zodResolver(assessmentFormSchema),
    defaultValues,
  });

  const submit = handleSubmit(async (values) => {
    setError(undefined);
    try {
      await onSubmit(values);
    } catch (caught) {
      setError(caught);
    }
  });

  const shown = (skills.data ?? []).filter((skill) =>
    skill.skill_name.toLowerCase().includes(filter.trim().toLowerCase()),
  );

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-6">
      <TextField label="Name" {...register('name')} error={errors.name?.message} />
      <Textarea
        label="Description (optional)"
        hint="Candidates see this before they start."
        rows={3}
        {...register('description')}
        error={errors.description?.message}
      />

      <Controller
        control={control}
        name="skillIds"
        render={({ field, fieldState }) => (
          <fieldset aria-describedby={`${skillsId}-error`} className="flex flex-col gap-3">
            <legend className="mb-2 text-[14px] font-medium text-slate-950">
              Skills ({field.value.length} of up to 8)
            </legend>
            <TextField
              label="Find a skill"
              value={filter}
              onChange={(event) => setFilter(event.target.value)}
            />
            <div className="grid max-h-64 gap-2 overflow-y-auto rounded-lg border border-slate-200 p-3 sm:grid-cols-2">
              {skills.isPending && <p className="text-[14px] text-slate-600">Loading skills…</p>}
              {skills.isError && (
                <p className="text-[14px] text-red-700">{describeError(skills.error)}</p>
              )}
              {shown.map((skill) => (
                <Checkbox
                  key={skill.skill_id}
                  label={skill.skill_name}
                  checked={field.value.includes(skill.skill_id)}
                  onChange={(event) =>
                    field.onChange(
                      event.target.checked
                        ? [...field.value, skill.skill_id]
                        : field.value.filter((id) => id !== skill.skill_id),
                    )
                  }
                />
              ))}
            </div>
            {fieldState.error && (
              <p id={`${skillsId}-error`} className="text-[14px] text-red-700">
                {fieldState.error.message}
              </p>
            )}
          </fieldset>
        )}
      />

      <div className="grid gap-4 sm:grid-cols-2">
        <Select
          label="Expected level"
          options={options(LEVEL_LABELS)}
          {...register('expectedLevel')}
        />
        <Select
          label="Assessment type"
          options={options(ASSESSMENT_TYPES)}
          {...register('assessmentType')}
        />
      </div>

      <Controller
        control={control}
        name="questionFormats"
        render={({ field, fieldState }) => (
          <fieldset className="flex flex-col gap-2">
            <legend className="mb-2 text-[14px] font-medium text-slate-950">
              Question formats
            </legend>
            {Object.entries(QUESTION_FORMATS).map(([format, label]) => (
              <Checkbox
                key={format}
                label={label}
                checked={field.value.includes(format as never)}
                onChange={(event) =>
                  field.onChange(
                    event.target.checked
                      ? [...field.value, format]
                      : field.value.filter((item) => item !== format),
                  )
                }
              />
            ))}
            {fieldState.error && (
              <p className="text-[14px] text-red-700">{fieldState.error.message}</p>
            )}
          </fieldset>
        )}
      />

      <div className="grid gap-4 sm:grid-cols-3">
        <TextField
          label="Questions"
          type="number"
          min={1}
          max={60}
          {...register('questionCount')}
          error={errors.questionCount?.message}
        />
        <TextField
          label="Time limit (minutes)"
          type="number"
          min={5}
          max={240}
          {...register('timeLimitMinutes')}
          error={errors.timeLimitMinutes?.message}
        />
        <TextField
          label="Pass mark (%)"
          type="number"
          min={0}
          max={100}
          {...register('passingScore')}
          error={errors.passingScore?.message}
        />
      </div>

      <fieldset className="flex flex-col gap-2">
        <legend className="mb-2 text-[14px] font-medium text-slate-950">
          Difficulty mix (% of questions, adds up to 100)
        </legend>
        <div className="grid gap-4 sm:grid-cols-3">
          <TextField
            label="Easy"
            type="number"
            {...register('easy')}
            error={errors.easy?.message}
          />
          <TextField
            label="Medium"
            type="number"
            {...register('medium')}
            error={errors.medium?.message}
          />
          <TextField
            label="Hard"
            type="number"
            {...register('hard')}
            error={errors.hard?.message}
          />
        </div>
      </fieldset>

      <Textarea
        label="Instructions for the AI (optional)"
        hint="For example: focus on SQL joins, use a retail setting. Never include personal details."
        rows={3}
        {...register('instructions')}
        error={errors.instructions?.message}
      />

      <div className="grid gap-4 sm:grid-cols-3">
        <TextField
          label="Invitations close (optional)"
          type="datetime-local"
          {...register('invitationDeadline')}
        />
        <TextField label="Opens (optional)" type="datetime-local" {...register('availableFrom')} />
        <TextField
          label="Closes (optional)"
          type="datetime-local"
          {...register('availableUntil')}
          error={errors.availableUntil?.message}
        />
      </div>

      <Checkbox
        label="Candidates may make their result public, so anyone with its number can verify it (answers and reports are never public)"
        {...register('allowPublicSharing')}
      />

      <fieldset className="flex flex-col gap-4">
        <legend className="mb-1 text-[14px] font-medium text-slate-950">Monitoring</legend>
        <p className="text-[14px] text-slate-600">
          Candidates see what is recorded and agree before they start. A browser cannot see other
          devices, screenshots or other programs, so this is not proctoring: events are evidence for
          a person to review, never proof. Nothing is recorded from the camera.
        </p>
        <div className="grid gap-4 sm:grid-cols-2">
          <Select
            label="Camera check before the start"
            options={[
              { value: 'off', label: 'Off' },
              { value: 'required', label: 'Required (checks a camera works; nothing is captured)' },
            ]}
            {...register('cameraCheck')}
          />
          <Select
            label="Fullscreen"
            options={[
              { value: 'off', label: 'Off' },
              { value: 'required', label: 'Required where the browser supports it' },
            ]}
            {...register('fullscreen')}
          />
        </div>
        <Checkbox
          label="Record switching to another tab or window"
          {...register('trackVisibility')}
        />
        <Checkbox label="Record copying, cutting and pasting" {...register('trackClipboard')} />
        <div className="grid gap-4 sm:grid-cols-3">
          <TextField
            label="Warn from event"
            type="number"
            {...register('warnFrom')}
            error={errors.warnFrom?.message}
          />
          <TextField
            label="Take action after"
            hint="events"
            type="number"
            {...register('flagAfter')}
            error={errors.flagAfter?.message}
          />
          <Select
            label="Action"
            options={options(THRESHOLD_ACTIONS)}
            {...register('thresholdAction')}
          />
        </div>
      </fieldset>

      {error !== undefined && <Alert variant="error">{describeError(error)}</Alert>}

      <div className="flex flex-wrap gap-3">
        <Button type="submit" isLoading={isSubmitting}>
          {submitLabel}
        </Button>
        {onCancel && (
          <Button type="button" variant="secondary" onClick={onCancel}>
            Cancel
          </Button>
        )}
      </div>
    </form>
  );
};
