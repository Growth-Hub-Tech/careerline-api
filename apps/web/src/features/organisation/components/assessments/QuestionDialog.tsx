import { useState } from 'react';
import { Controller, useFieldArray, useForm } from 'react-hook-form';
import { zodResolver } from '@hookform/resolvers/zod';
import { Alert } from '@careerline/ui/Alert';
import { Button } from '@careerline/ui/Button';
import { Checkbox } from '@careerline/ui/Checkbox';
import { Dialog } from '@careerline/ui/Dialog';
import { Select } from '@careerline/ui/Select';
import { TextField } from '@careerline/ui/TextField';
import { Textarea } from '@careerline/ui/Textarea';
import { describeError } from '@careerline/shared';
import type { AssessmentQuestion, AssessmentVersion } from '@careerline/shared';
import {
  assessmentQuestionSchema,
  fieldName,
  isChoiceFormat,
  isRubricFormat,
  linesOf,
  type AssessmentQuestionInputValues,
  type AssessmentQuestionValues,
} from '@careerline/validation';
import { useSaveQuestion } from '../../api/assessments';
import { DIFFICULTIES, QUESTION_FORMATS } from '../../lib/assessments';

const TRUE_FALSE = ['True', 'False'];

interface QuestionDialogProps {
  readonly version: AssessmentVersion;
  // The question to change; leave it out to write a new one
  readonly question?: AssessmentQuestion;
  readonly onClose: () => void;
}

const NEW_CRITERIA = [
  { description: '', points: 1 },
  { description: '', points: 1 },
];

const startValues = (
  version: AssessmentVersion,
  question?: AssessmentQuestion,
): AssessmentQuestionInputValues =>
  question
    ? {
        skillId: question.skill_id,
        format: question.format,
        difficulty: question.difficulty,
        prompt: question.prompt,
        options: [...question.options],
        correct: [...question.correct],
        accepted: (question.accepted ?? []).join('\n'),
        rubric: (question.rubric ?? []).map(({ description, points }) => ({ description, points })),
        fields: (question.fields ?? []).map((field) => field.label).join('\n'),
        language: question.language ?? '',
      }
    : {
        skillId: version.skills[0]?.skill_id ?? 0,
        format: 'single_choice',
        difficulty: 'medium',
        prompt: '',
        options: ['', ''],
        correct: [],
        accepted: '',
        rubric: NEW_CRITERIA,
        fields: '',
        language: '',
      };

// What the API takes: each format sends only its own parts
const toQuestion = (values: AssessmentQuestionValues, explanation: string | null) => {
  const choice = isChoiceFormat(values.format);
  const rubric = isRubricFormat(values.format);
  return {
    skill_id: values.skillId,
    format: values.format,
    difficulty: values.difficulty,
    prompt: values.prompt,
    options: choice ? values.options : [],
    correct: choice ? values.correct : [],
    explanation,
    accepted: values.format === 'short_text' ? linesOf(values.accepted) : [],
    rubric: rubric
      ? values.rubric.map((criterion, index) => ({ id: `c${index + 1}`, ...criterion }))
      : [],
    fields:
      values.format === 'structured'
        ? linesOf(values.fields).map((label, index) => ({ name: fieldName(label, index), label }))
        : [],
    language: values.format === 'code' ? values.language || null : null,
  };
};

export const QuestionDialog = ({ version, question, onClose }: QuestionDialogProps) => {
  const save = useSaveQuestion(version.assessment_id, version.version_id);
  const [error, setError] = useState<unknown>();
  const {
    register,
    control,
    handleSubmit,
    watch,
    setValue,
    formState: { errors, isSubmitting },
  } = useForm<AssessmentQuestionInputValues, unknown, AssessmentQuestionValues>({
    resolver: zodResolver(assessmentQuestionSchema),
    defaultValues: startValues(version, question),
  });
  const criteria = useFieldArray({ control, name: 'rubric' });
  const options = watch('options');
  const format = watch('format');
  const choice = isChoiceFormat(format);

  const submit = handleSubmit(async (values) => {
    setError(undefined);
    try {
      await save.mutateAsync({
        questionId: question?.question_id,
        question: toQuestion(values, question?.explanation ?? null),
      });
      onClose();
    } catch (caught) {
      setError(caught);
    }
  });

  const changeFormat = (next: AssessmentQuestionValues['format']) => {
    setValue('format', next);
    if (isChoiceFormat(next) && options.length < 2) setValue('options', ['', '']);
    if (next === 'true_false') {
      setValue('options', TRUE_FALSE);
      setValue('correct', [0]);
    }
  };

  return (
    <Dialog
      open
      onClose={onClose}
      title={question ? `Edit question ${question.position}` : 'Add a question'}
      footer={
        <div className="flex flex-wrap justify-end gap-3">
          <Button variant="secondary" onClick={onClose}>
            Cancel
          </Button>
          <Button onClick={submit} isLoading={isSubmitting}>
            Save question
          </Button>
        </div>
      }
    >
      <form onSubmit={submit} noValidate className="flex flex-col gap-4">
        <div className="grid gap-4 sm:grid-cols-3">
          <Controller
            control={control}
            name="skillId"
            render={({ field }) => (
              <Select
                label="Skill"
                options={version.skills.map((skill) => ({
                  value: String(skill.skill_id),
                  label: skill.skill_name,
                }))}
                value={String(field.value)}
                onChange={(event) => field.onChange(Number(event.target.value))}
              />
            )}
          />
          <Select
            label="Format"
            options={Object.entries(QUESTION_FORMATS).map(([value, label]) => ({ value, label }))}
            value={format}
            onChange={(event) =>
              changeFormat(event.target.value as AssessmentQuestionValues['format'])
            }
          />
          <Select
            label="Difficulty"
            options={Object.entries(DIFFICULTIES).map(([value, label]) => ({ value, label }))}
            {...register('difficulty')}
          />
        </div>
        <Textarea
          label="Question"
          rows={3}
          {...register('prompt')}
          error={errors.prompt?.message}
        />

        {format === 'short_text' && (
          <Textarea
            label="Accepted answers (one per line)"
            hint="Matched ignoring case, spaces and punctuation; other answers are checked by AI for the same meaning."
            rows={3}
            {...register('accepted')}
            error={errors.accepted?.message}
          />
        )}
        {format === 'structured' && (
          <Textarea
            label="Fields to fill in (one per line)"
            rows={3}
            {...register('fields')}
            error={errors.fields?.message}
          />
        )}
        {format === 'code' && (
          <TextField
            label="Language"
            placeholder="e.g. Python"
            {...register('language')}
            error={errors.language?.message}
          />
        )}
        {isRubricFormat(format) && (
          <fieldset className="flex flex-col gap-3">
            <legend className="mb-1 text-[14px] font-medium text-slate-950">
              Rubric: what a good answer shows
            </legend>
            <p className="text-[13px] text-slate-500">
              AI judges whether the answer meets each criterion; the points come from this rubric.
              {format === 'code' && ' Code is read, never run.'}
            </p>
            {criteria.fields.map((criterion, index) => (
              <div key={criterion.id} className="flex flex-col gap-3 sm:flex-row sm:items-end">
                <div className="flex-1">
                  <TextField
                    label={`Criterion ${index + 1}`}
                    {...register(`rubric.${index}.description`)}
                    error={errors.rubric?.[index]?.description?.message}
                  />
                </div>
                <div className="sm:w-28">
                  <TextField
                    label="Points"
                    type="number"
                    min={1}
                    max={100}
                    {...register(`rubric.${index}.points`, { valueAsNumber: true })}
                    error={errors.rubric?.[index]?.points?.message}
                  />
                </div>
                {criteria.fields.length > 2 && (
                  <Button variant="transparent" onClick={() => criteria.remove(index)}>
                    Remove
                  </Button>
                )}
              </div>
            ))}
            {criteria.fields.length < 12 && (
              <Button
                variant="secondary"
                className="w-fit"
                onClick={() => criteria.append({ description: '', points: 1 })}
              >
                Add a criterion
              </Button>
            )}
            {errors.rubric?.message && (
              <p className="text-[14px] text-red-700">{errors.rubric.message}</p>
            )}
          </fieldset>
        )}

        {choice && (
          <Controller
            control={control}
            name="correct"
            render={({ field }) => (
              <fieldset className="flex flex-col gap-3">
                <legend className="mb-1 text-[14px] font-medium text-slate-950">
                  Options (tick the right {format === 'multiple_choice' ? 'answers' : 'answer'})
                </legend>
                {/* Options are plain strings with no id of their own; the position is their identity */}
                {options.map((_, index) => (
                  <div key={index} className="flex items-end gap-3">
                    <Checkbox
                      label={<span className="sr-only">Option {index + 1} is right</span>}
                      checked={field.value.includes(index)}
                      onChange={(event) => {
                        if (format !== 'multiple_choice') {
                          field.onChange(event.target.checked ? [index] : []);
                          return;
                        }
                        field.onChange(
                          event.target.checked
                            ? [...field.value, index].sort((a, b) => a - b)
                            : field.value.filter((item) => item !== index),
                        );
                      }}
                    />
                    <div className="flex-1">
                      <TextField
                        label={`Option ${index + 1}`}
                        readOnly={format === 'true_false'}
                        {...register(`options.${index}`)}
                        error={errors.options?.[index]?.message}
                      />
                    </div>
                    {format !== 'true_false' && options.length > 2 && (
                      <Button
                        variant="transparent"
                        onClick={() => {
                          setValue(
                            'options',
                            options.filter((__, item) => item !== index),
                          );
                          field.onChange(
                            field.value
                              .filter((item) => item !== index)
                              .map((item) => (item > index ? item - 1 : item)),
                          );
                        }}
                      >
                        Remove
                      </Button>
                    )}
                  </div>
                ))}
                {format !== 'true_false' && options.length < 6 && (
                  <Button
                    variant="secondary"
                    className="w-fit"
                    onClick={() => setValue('options', [...options, ''])}
                  >
                    Add an option
                  </Button>
                )}
                {(errors.options?.message ?? errors.correct?.message) && (
                  <p className="text-[14px] text-red-700">
                    {errors.options?.message ?? errors.correct?.message}
                  </p>
                )}
              </fieldset>
            )}
          />
        )}
        {error !== undefined && <Alert variant="error">{describeError(error)}</Alert>}
      </form>
    </Dialog>
  );
};
