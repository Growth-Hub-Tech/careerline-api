import { useState } from 'react';
import { Textarea } from '@careerline/ui/Textarea';
import type { AssessmentAttemptQuestion } from '@careerline/shared';

type Response = Record<string, unknown>;

interface CandidateQuestionProps {
  readonly question: AssessmentAttemptQuestion;
  readonly chosen?: readonly number[];
  readonly response?: Response;
  // Leave both out for a read-only preview
  readonly onChoose?: (selected: number[]) => void;
  readonly onRespond?: (response: Response) => void;
  readonly disabled?: boolean;
}

const textOf = (response: Response | undefined, key: 'text' | 'code') => {
  const value = response?.[key];
  return typeof value === 'string' ? value : '';
};

const fieldsOf = (response: Response | undefined): Record<string, string> => {
  const fields = response?.fields;
  return fields && typeof fields === 'object' ? (fields as Record<string, string>) : {};
};

// A written answer is saved when the field loses focus, not on every key
const WrittenAnswer = ({
  question,
  response,
  onRespond,
  disabled,
}: Omit<CandidateQuestionProps, 'chosen' | 'onChoose'>) => {
  const key = question.format === 'code' ? 'code' : 'text';
  const saved = textOf(response, key);
  const [draft, setDraft] = useState(saved);
  const readOnly = !onRespond;
  const label =
    question.format === 'code'
      ? `Your code${question.language ? ` (${question.language})` : ''}`
      : 'Your answer';

  return (
    <Textarea
      label={label}
      rows={question.format === 'short_text' ? 2 : question.format === 'code' ? 12 : 6}
      maxLength={question.max_length ?? undefined}
      spellCheck={question.format !== 'code'}
      className={question.format === 'code' ? 'font-mono' : undefined}
      value={draft}
      readOnly={readOnly}
      disabled={disabled}
      onChange={(event) => setDraft(event.target.value)}
      onBlur={() => {
        if (onRespond && draft !== saved) onRespond({ [key]: draft });
      }}
    />
  );
};

const StructuredAnswer = ({
  question,
  response,
  onRespond,
  disabled,
}: Omit<CandidateQuestionProps, 'chosen' | 'onChoose'>) => {
  const saved = fieldsOf(response);
  const [draft, setDraft] = useState<Record<string, string>>(saved);

  return (
    <div className="flex flex-col gap-3">
      {(question.fields ?? []).map((field) => (
        <Textarea
          key={field.name}
          label={field.label}
          rows={2}
          value={draft[field.name] ?? ''}
          readOnly={!onRespond}
          disabled={disabled}
          onChange={(event) => setDraft({ ...draft, [field.name]: event.target.value })}
          onBlur={() => {
            if (onRespond && (draft[field.name] ?? '') !== (saved[field.name] ?? ''))
              onRespond({ fields: draft });
          }}
        />
      ))}
    </div>
  );
};

/** One question as the candidate sees it: options to choose, or a written answer. */
export const CandidateQuestion = ({
  question,
  chosen = [],
  response,
  onChoose,
  onRespond,
  disabled,
}: CandidateQuestionProps) => {
  const many = question.choose === 'one_or_more';
  const isChoice = question.choose !== null && question.choose !== undefined;

  return (
    <fieldset className="flex flex-col gap-3">
      <legend className="text-[16px] font-medium whitespace-pre-line text-slate-800">
        {question.position}. {question.prompt}
        {many && (
          <span className="block text-[13px] font-normal text-slate-500">
            Choose every correct answer
          </span>
        )}
      </legend>
      {isChoice &&
        question.options.map((option, index) => {
          const checked = chosen.includes(index);
          return (
            <label
              key={option}
              className="flex cursor-pointer items-start gap-3 rounded-lg border border-slate-200 px-4 py-3 has-[:checked]:border-indigo-600 has-[:checked]:bg-indigo-50"
            >
              <input
                type={many ? 'checkbox' : 'radio'}
                name={`question-${question.question_id}`}
                className="mt-1"
                checked={checked}
                disabled={disabled || !onChoose}
                onChange={() =>
                  onChoose?.(
                    many
                      ? checked
                        ? chosen.filter((i) => i !== index)
                        : [...chosen, index]
                      : [index],
                  )
                }
              />
              <span className="text-[15px] text-slate-700">{option}</span>
            </label>
          );
        })}
      {!isChoice &&
        (question.format === 'structured' ? (
          <StructuredAnswer
            question={question}
            response={response}
            onRespond={onRespond}
            disabled={disabled}
          />
        ) : (
          <WrittenAnswer
            question={question}
            response={response}
            onRespond={onRespond}
            disabled={disabled}
          />
        ))}
    </fieldset>
  );
};
