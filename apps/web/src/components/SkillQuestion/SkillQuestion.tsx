import { useId } from 'react';
import { Button } from '@careerline/ui/Button';

interface SkillOption {
  readonly value: string;
  readonly label: string;
}

interface SkillQuestionProps {
  readonly questionNumber: number;
  readonly questionCount: number;
  readonly text: string;
  readonly options: readonly SkillOption[];
  readonly selected?: string;
  readonly onChange: (value: string) => void;
  readonly onNext: () => void;
  readonly isLast?: boolean;
  readonly isSubmitting?: boolean;
}

export const SkillQuestion = ({
  questionNumber,
  questionCount,
  text,
  options,
  selected,
  onChange,
  onNext,
  isLast = false,
  isSubmitting = false,
}: SkillQuestionProps) => {
  const groupId = useId();
  const progressId = `${groupId}-progress`;
  const headingId = `${groupId}-question`;
  const percent = questionCount > 0 ? (questionNumber / questionCount) * 100 : 0;

  return (
    <section aria-labelledby={headingId} className="flex w-full flex-col gap-6">
      <div className="flex max-w-[470px] flex-col gap-2">
        <p id={progressId} className="text-[12px] font-semibold text-slate-950">
          Question {questionNumber} of {questionCount}
        </p>
        <div
          role="progressbar"
          aria-labelledby={progressId}
          aria-valuemin={0}
          aria-valuemax={questionCount}
          aria-valuenow={questionNumber}
          className="h-1.5 w-full overflow-hidden rounded-full bg-slate-100"
        >
          <div
            className="h-full rounded-full bg-amber-500 transition-[width] duration-300"
            style={{ width: `${percent}%` }}
          />
        </div>
      </div>

      <h2
        id={headingId}
        className="max-w-[28ch] text-[22px] leading-[1.25] font-bold text-slate-700 sm:text-[26px]"
      >
        {text}
      </h2>

      <div className="mt-4 flex max-w-[500px] flex-col gap-6">
        <div
          role="radiogroup"
          aria-labelledby={headingId}
          className="flex flex-col gap-2 rounded-lg border border-slate-200 p-6 shadow-[0_2px_6px_rgba(32,37,49,0.08)]"
        >
          {options.map((option) => (
            <label
              key={option.value}
              className="group flex min-h-14 cursor-pointer items-center justify-between gap-4 rounded-lg border border-slate-200 bg-white px-4 py-3 transition-colors hover:bg-gray-50 has-checked:border-indigo-600 has-checked:bg-indigo-50 has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-indigo-600"
            >
              <span className="text-[18px] text-slate-700 sm:text-[22px]">{option.label}</span>
              <input
                type="radio"
                name={groupId}
                value={option.value}
                checked={selected === option.value}
                onChange={() => onChange(option.value)}
                className="sr-only"
              />
              <span
                aria-hidden="true"
                className="size-5 shrink-0 rounded-full bg-gray-200 transition-colors group-has-checked:border-[6px] group-has-checked:border-indigo-600 group-has-checked:bg-white"
              />
            </label>
          ))}
        </div>

        <Button
          variant="accent"
          disabled={selected === undefined}
          isLoading={isSubmitting}
          onClick={onNext}
          className="h-11 text-[16px]"
        >
          {isSubmitting ? 'Sending...' : isLast ? 'Submit test' : 'Save & Next'}
        </Button>
      </div>
    </section>
  );
};
