import { useEffect, useId, type ReactNode } from 'react';
import { Button } from '@careerline/ui/Button';

interface QuestionOption {
  readonly value: string;
  readonly label: string;
}

interface QuestionCardProps {
  readonly text: string;
  readonly options: readonly QuestionOption[];
  readonly selected: readonly string[];
  readonly multiple?: boolean;
  readonly scale?: boolean;
  readonly error?: string;
  /** Share of the questionnaire answered, 0 to 100 */
  readonly answeredPercent: number;
  /** Shown beside the options */
  readonly illustration?: ReactNode;
  readonly onChange: (values: string[]) => void;
  readonly onNext: () => void;
  readonly onBack?: () => void;
  readonly isLast?: boolean;
}

// Half-open ring: 270 degrees of a circle, with the gap at the bottom
const RADIUS = 52;
const RING = 2 * Math.PI * RADIUS;
const ARC = RING * 0.75;

const AnsweredGauge = ({ percent }: { percent: number }) => {
  const value = Math.round(Math.min(Math.max(percent, 0), 100));

  return (
    <div className="relative size-[88px] sm:size-[120px]">
      <svg viewBox="0 0 120 120" aria-hidden="true" className="size-full rotate-[135deg]">
        <circle
          cx="60"
          cy="60"
          r={RADIUS}
          fill="none"
          strokeWidth="10"
          strokeLinecap="round"
          strokeDasharray={`${ARC} ${RING}`}
          className="stroke-slate-100"
        />
        <circle
          cx="60"
          cy="60"
          r={RADIUS}
          fill="none"
          strokeWidth="10"
          strokeLinecap="round"
          strokeDasharray={`${(ARC * value) / 100} ${RING}`}
          className="stroke-terracotta-600 transition-[stroke-dasharray] duration-300"
        />
      </svg>
      <p className="absolute inset-0 flex items-center justify-center text-[24px] font-medium text-slate-950 sm:text-[32px]">
        <span aria-hidden="true">{value}%</span>
        <span className="sr-only">{value}% of the questions answered</span>
      </p>
    </div>
  );
};

const isTyping = (target: EventTarget | null) =>
  target instanceof HTMLElement &&
  (target.isContentEditable ||
    ['TEXTAREA', 'SELECT'].includes(target.tagName) ||
    (target instanceof HTMLInputElement && !['radio', 'checkbox'].includes(target.type)));

export const QuestionCard = ({
  text,
  options,
  selected,
  multiple = false,
  scale = false,
  error,
  answeredPercent,
  illustration,
  onChange,
  onNext,
  onBack,
  isLast = false,
}: QuestionCardProps) => {
  const groupId = useId();
  const headingId = `${groupId}-question`;
  const errorId = `${groupId}-error`;

  const choose = (value: string) =>
    onChange(
      multiple
        ? selected.includes(value)
          ? selected.filter((item) => item !== value)
          : [...selected, value]
        : [value],
    );

  // Number keys pick an option, as the numbers on each option show
  useEffect(() => {
    const onKey = (event: KeyboardEvent) => {
      if (event.altKey || event.ctrlKey || event.metaKey) return;
      if (isTyping(event.target)) return;
      if (event.target instanceof HTMLElement && event.target.closest('[role="dialog"]')) return;
      const option = options[Number(event.key) - 1];
      if (!option) return;
      event.preventDefault();
      choose(option.value);
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  });

  const hint = multiple
    ? 'Select all that apply.'
    : scale
      ? 'Choose the point on the scale that fits you best.'
      : null;

  return (
    <section aria-labelledby={headingId} className="flex w-full flex-col gap-8 sm:gap-10">
      <div className="flex flex-col items-center gap-3 text-center">
        <h2
          id={headingId}
          className="max-w-[32ch] font-heading text-[24px] leading-[1.25] font-bold text-slate-950 sm:text-[32px]"
        >
          {text}
        </h2>
        {hint && <p className="text-[15px] text-slate-600">{hint}</p>}
      </div>

      <div
        className={`grid items-start gap-8 lg:gap-16 ${illustration ? 'lg:grid-cols-[minmax(0,560px)_minmax(0,1fr)]' : ''}`}
      >
        {illustration && <div className="hidden lg:block">{illustration}</div>}

        <div className="flex flex-col gap-3">
          <div
            role={multiple ? 'group' : 'radiogroup'}
            aria-labelledby={headingId}
            aria-invalid={error ? true : undefined}
            aria-describedby={error ? errorId : undefined}
            className="flex flex-col gap-4 lg:pt-9"
          >
            {options.map((option, index) => (
              <label
                key={option.value}
                className={`flex min-h-16 cursor-pointer items-center justify-between gap-4 rounded-lg border px-6 py-4 transition-colors has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-indigo-600 has-checked:border-indigo-700 has-checked:bg-indigo-600 has-checked:text-white ${
                  error
                    ? 'border-red-600 bg-white text-slate-800'
                    : 'border-slate-700 bg-white text-slate-800 hover:bg-indigo-50'
                }`}
              >
                <input
                  type={multiple ? 'checkbox' : 'radio'}
                  name={groupId}
                  value={option.value}
                  checked={selected.includes(option.value)}
                  onChange={() => choose(option.value)}
                  className="sr-only"
                />
                <span className="text-[16px] sm:text-[18px]">{option.label}</span>
                {index < 9 && (
                  <kbd
                    aria-hidden="true"
                    className="flex size-6 shrink-0 items-center justify-center rounded-md border border-current font-sans text-[13px]"
                  >
                    {index + 1}
                  </kbd>
                )}
              </label>
            ))}
          </div>

          {error && (
            <p id={errorId} role="alert" className="text-[14px] text-red-700">
              {error}
            </p>
          )}
        </div>
      </div>

      <div className="fixed inset-x-0 bottom-0 z-10 px-3 sm:px-8">
        <div className="mx-auto flex max-w-[1376px] items-center justify-between gap-4 rounded-t-3xl bg-white px-5 py-3 shadow-[0_-4px_24px_rgba(32,37,49,0.06)] sm:px-16 sm:py-6">
          <AnsweredGauge percent={answeredPercent} />
          <div className="flex items-center gap-3">
            {onBack && (
              <Button variant="transparent" fullWidth={false} onClick={onBack}>
                Back
              </Button>
            )}
            <Button
              variant="secondary"
              fullWidth={false}
              disabled={selected.length === 0}
              onClick={onNext}
              className="px-6"
            >
              {isLast ? 'Generate Result' : 'Submit Answer'}
            </Button>
          </div>
        </div>
      </div>
    </section>
  );
};
