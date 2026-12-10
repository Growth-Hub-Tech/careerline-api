import { useState } from 'react';
import { Controller, useForm } from 'react-hook-form';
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
import { assessmentQuestionSchema, type AssessmentQuestionValues } from '@careerline/validation';
import { useSaveQuestion } from '../../api/assessments';
import { DIFFICULTIES, QUESTION_FORMATS } from '../../lib/assessments';

const TRUE_FALSE = ['True', 'False'];

interface QuestionDialogProps {
  readonly version: AssessmentVersion;
  // The question to change; leave it out to write a new one
  readonly question?: AssessmentQuestion;
  readonly onClose: () => void;
}

const startValues = (version: AssessmentVersion, question?: AssessmentQuestion) =>
  question
    ? {
        skillId: question.skill_id,
        format: question.format,
        difficulty: question.difficulty,
        prompt: question.prompt,
        options: [...question.options],
        correct: [...question.correct],
      }
    : {
        skillId: version.skills[0]?.skill_id ?? 0,
        format: 'single_choice' as const,
        difficulty: 'medium' as const,
        prompt: '',
        options: ['', ''],
        correct: [],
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
  } = useForm<AssessmentQuestionValues>({
    resolver: zodResolver(assessmentQuestionSchema),
    defaultValues: startValues(version, question),
  });
  const options = watch('options');
  const format = watch('format');

  const submit = handleSubmit(async (values) => {
    setError(undefined);
    try {
      await save.mutateAsync({
        questionId: question?.question_id,
        question: {
          skill_id: values.skillId,
          format: values.format,
          difficulty: values.difficulty,
          prompt: values.prompt,
          options: values.options,
          correct: values.correct,
          explanation: question?.explanation ?? null,
        },
      });
      onClose();
    } catch (caught) {
      setError(caught);
    }
  });

  const changeFormat = (next: AssessmentQuestionValues['format']) => {
    setValue('format', next);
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
        {error !== undefined && <Alert variant="error">{describeError(error)}</Alert>}
      </form>
    </Dialog>
  );
};
