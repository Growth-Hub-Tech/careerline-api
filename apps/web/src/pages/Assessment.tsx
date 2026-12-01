import { useEffect, useState, type ReactNode } from 'react';
import { useQuery } from '@tanstack/react-query';
import { useLocation, useNavigate } from 'react-router-dom';
import { LuClock, LuSmile, LuTarget, LuWallet, LuX } from 'react-icons/lu';
import type { IconType } from 'react-icons';
import { Alert } from '../components/Alert';
import { AuthHeader } from '../components/Auth';
import { Button } from '../components/Button';
import { ConfirmDialog } from '../components/Dialog';
import { Spinner } from '../components/Loader';
import { ProgressBar } from '../components/ProgressBar';
import { QuestionCard } from '../components/QuestionCard';
import type { IntakeQuestion, IntakeQuestionnaire, IntakeSubmission } from '../lib/api';
import { describeError } from '../lib/api/describeError';
import { beginnerQueries } from '../lib/api/queries';
import type { FlaggedAnswers } from '../lib/beginner/flaggedAnswers';
import { readIntakeProgress, saveIntakeProgress } from '../lib/beginner/intakeProgress';

const SECTIONS: Record<IntakeQuestion['section'], { title: string; icon: IconType }> = {
  personality: { title: 'Personality', icon: LuSmile },
  goals: { title: 'Goals', icon: LuTarget },
  time: { title: 'Time', icon: LuClock },
  finances: { title: 'Finances', icon: LuWallet },
};

const SectionArt = ({ section }: { section: IntakeQuestion['section'] }) => {
  const { title, icon: Icon } = SECTIONS[section];

  return (
    <div className="rounded-3xl bg-white p-6">
      <div className="flex aspect-[512/352] flex-col items-center justify-center gap-4 rounded-3xl bg-indigo-100 text-indigo-600">
        <Icon size={96} strokeWidth={1.25} aria-hidden="true" />
        <p className="text-[16px] font-medium text-indigo-800">{title}</p>
      </div>
    </div>
  );
};

const AssessmentFrame = ({ children }: { children: ReactNode }) => (
  <div className="flex min-h-dvh flex-col bg-gray-50">
    <AuthHeader />

    <main className="flex flex-1 flex-col px-5 pt-8 pb-40 sm:px-10 sm:pt-10 lg:px-[100px]">
      <h1 className="sr-only">Career assessment</h1>
      {children}
    </main>
  </div>
);

const Centred = ({ children }: { children: ReactNode }) => (
  <div className="flex flex-1 items-center justify-center">{children}</div>
);

interface Returned {
  readonly submission?: IntakeSubmission;
  readonly flagged?: FlaggedAnswers;
}

interface QuestionnaireProps {
  readonly questionnaire: IntakeQuestionnaire;
  readonly returned: Returned | null;
}

// Answers the server sent back to fix come first; otherwise carry on from this device
const startFrom = ({ questions, version }: IntakeQuestionnaire, returned: Returned | null) => {
  if (returned?.submission?.version !== version) {
    const saved = readIntakeProgress();
    if (saved?.version !== version) return { answers: {}, flagged: {}, index: 0 };
    const answers = Object.fromEntries(
      questions
        .filter((item) => item.question_id in saved.answers)
        .map((item) => [item.question_id, [...saved.answers[item.question_id]]]),
    );
    return { answers, flagged: {}, index: Math.min(saved.index, questions.length - 1) };
  }

  const known = new Set(questions.map((item) => item.question_id));
  const answers: Record<string, string[]> = {};
  returned.submission.answers.forEach((answer) => {
    if (known.has(answer.question_id)) answers[answer.question_id] = [...answer.values];
  });
  const flagged = returned.flagged ?? {};
  const index = questions.findIndex((item) => item.question_id in flagged);

  return { answers, flagged, index: Math.max(index, 0) };
};

const Questionnaire = ({ questionnaire, returned }: QuestionnaireProps) => {
  const navigate = useNavigate();
  const { questions, version } = questionnaire;
  const [start] = useState(() => startFrom(questionnaire, returned));
  const [index, setIndex] = useState(start.index);
  const [answers, setAnswers] = useState<Record<string, string[]>>(start.answers);
  const [flagged, setFlagged] = useState<FlaggedAnswers>(start.flagged);
  const [leaving, setLeaving] = useState(false);

  useEffect(() => saveIntakeProgress({ version, index, answers }), [version, index, answers]);

  const question = questions[index];
  const isLast = index === questions.length - 1;
  const answered = questions.filter((item) => (answers[item.question_id] ?? []).length > 0).length;

  const onNext = () => {
    if (!isLast) {
      setIndex((current) => current + 1);
      return;
    }

    navigate('/assessment/processing', {
      state: {
        submission: {
          version,
          answers: questions.map((item) => ({
            question_id: item.question_id,
            values: answers[item.question_id] ?? [],
          })),
        },
      },
    });
  };

  return (
    <div className="mx-auto flex w-full max-w-[1240px] flex-col gap-10 sm:gap-14">
      <div className="flex items-center gap-6">
        <button
          type="button"
          aria-label="Leave the assessment"
          onClick={() => setLeaving(true)}
          className="flex size-10 shrink-0 cursor-pointer items-center justify-center rounded-full bg-gray-300 text-white transition-colors hover:bg-gray-400 focus-ring"
        >
          <LuX size={22} aria-hidden="true" />
        </button>
        <ProgressBar
          label={`Question ${index + 1} of ${questions.length}`}
          value={index + 1}
          max={questions.length}
          hideLabel
          variant="mint"
          trackClassName="bg-white"
          className="flex-1"
        />
      </div>

      <QuestionCard
        key={question.question_id}
        text={question.text}
        options={question.options}
        selected={answers[question.question_id] ?? []}
        multiple={question.kind === 'multi_choice'}
        scale={question.kind === 'scale'}
        error={flagged[question.question_id]}
        answeredPercent={(answered / questions.length) * 100}
        illustration={<SectionArt section={question.section} />}
        onChange={(values) => {
          setAnswers((current) => ({ ...current, [question.question_id]: values }));
          setFlagged(({ [question.question_id]: _fixed, ...rest }) => rest);
        }}
        onNext={onNext}
        onBack={index > 0 ? () => setIndex((current) => current - 1) : undefined}
        isLast={isLast}
      />

      <ConfirmDialog
        open={leaving}
        title="Leave the assessment?"
        description="Your answers are saved on this device. Come back any time to continue where you stopped."
        confirmLabel="Leave"
        cancelLabel="Keep going"
        onConfirm={() => navigate('/dashboard')}
        onClose={() => setLeaving(false)}
      />
    </div>
  );
};

export const Assessment = () => {
  const location = useLocation() as { state: Returned | null };
  const intake = useQuery(beginnerQueries.intake());
  const questionnaire = intake.data;

  if (!questionnaire && !intake.isError) {
    return (
      <AssessmentFrame>
        <Centred>
          <Spinner size="lg" label="Loading your questions" />
        </Centred>
      </AssessmentFrame>
    );
  }

  if (!questionnaire) {
    return (
      <AssessmentFrame>
        <Centred>
          <div className="flex w-full max-w-[480px] flex-col gap-4 rounded-xl bg-white p-6">
            <Alert variant="error">{describeError(intake.error)}</Alert>
            <Button fullWidth={false} onClick={() => void intake.refetch()}>
              Try again
            </Button>
          </div>
        </Centred>
      </AssessmentFrame>
    );
  }

  if (questionnaire.questions.length === 0) {
    return (
      <AssessmentFrame>
        <Centred>
          <div className="w-full max-w-[480px] rounded-xl bg-white p-6">
            <Alert variant="info">There are no questions to answer yet. Check back soon.</Alert>
          </div>
        </Centred>
      </AssessmentFrame>
    );
  }

  return (
    <AssessmentFrame>
      <Questionnaire questionnaire={questionnaire} returned={location.state} />
    </AssessmentFrame>
  );
};
