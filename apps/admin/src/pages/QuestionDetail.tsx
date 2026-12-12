import { useState } from 'react';
import { Link, useParams } from 'react-router-dom';
import { useMutation, useQuery } from '@tanstack/react-query';
import {
  API_ROUTES,
  describeError,
  formatDate,
  type BankQuestion,
  type BankQuestionUpdate,
} from '@careerline/shared';
import { bankEditSchema, type BankEditValues } from '@careerline/validation';
import { Alert } from '@careerline/ui/Alert';
import { Button } from '@careerline/ui/Button';
import { Checkbox } from '@careerline/ui/Checkbox';
import { QueryState } from '@careerline/ui/PageState';
import { Section } from '@careerline/ui/Section';
import { Stat } from '@careerline/ui/Stat';
import { Textarea } from '@careerline/ui/Textarea';
import { TextField } from '@careerline/ui/TextField';
import { QuestionStatus } from '../components/QuestionStatus';
import { adminKeys, adminQueries, apiPatch, apiPost } from '../lib/api';
import { queryClient } from '../lib/queryClient';

const refresh = () =>
  Promise.all([
    queryClient.invalidateQueries({ queryKey: adminKeys.bank }),
    queryClient.invalidateQueries({ queryKey: ['admin', 'audit-log'] }),
  ]);

const EditForm = ({ question, onDone }: { question: BankQuestion; onDone: () => void }) => {
  const [values, setValues] = useState<BankEditValues>({
    prompt: question.prompt,
    explanation: question.explanation ?? '',
    options: question.options.map((o) => o.text),
    correct: question.options.flatMap((o, i) => (o.is_correct ? [i] : [])),
    accepted: ((question.answer_key?.accepted as string[] | undefined) ?? []).slice(),
  });
  const [problem, setProblem] = useState<string>();
  const single = question.format === 'single_choice' || question.format === 'true_false';
  const save = useMutation({
    mutationFn: (body: BankQuestionUpdate) =>
      apiPatch<BankQuestion>(API_ROUTES.admin.questionBank.question(question.question_id), body),
    onSuccess: () => refresh().then(onDone),
  });

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    const parsed = bankEditSchema.safeParse(values);
    if (!parsed.success) {
      setProblem(parsed.error.issues[0]?.message);
      return;
    }
    setProblem(undefined);
    const v = parsed.data;
    const body: BankQuestionUpdate = { prompt: v.prompt, explanation: v.explanation || null };
    if (question.options.length) Object.assign(body, { options: v.options, correct: v.correct });
    if (question.format === 'short_text') body.accepted = v.accepted.filter((a) => a.trim() !== '');
    save.mutate(body);
  };

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      {problem && <Alert variant="error">{problem}</Alert>}
      {save.isError && <Alert variant="error">{describeError(save.error)}</Alert>}
      <Textarea
        label="Question"
        value={values.prompt}
        maxLength={4000}
        onChange={(event) => setValues({ ...values, prompt: event.target.value })}
      />
      {values.options.map((text, index) => (
        <div key={question.options[index]?.option_id ?? index} className="flex items-end gap-3">
          <div className="flex-1">
            <TextField
              label={`Option ${index + 1}`}
              value={text}
              maxLength={500}
              onChange={(event) => {
                const options = values.options.slice();
                options[index] = event.target.value;
                setValues({ ...values, options });
              }}
            />
          </div>
          <Checkbox
            label="Right answer"
            checked={values.correct.includes(index)}
            onChange={(event) => {
              const others = single ? [] : values.correct.filter((i) => i !== index);
              setValues({
                ...values,
                correct: event.target.checked ? [...others, index] : others,
              });
            }}
          />
        </div>
      ))}
      {question.format === 'short_text' && (
        <TextField
          label="Accepted answers"
          hint="Separate them with a | ; they match after ignoring case, spaces and punctuation"
          value={values.accepted.join(' | ')}
          onChange={(event) =>
            setValues({ ...values, accepted: event.target.value.split('|').map((a) => a.trim()) })
          }
        />
      )}
      <Textarea
        label="Explanation (shown after a test)"
        value={values.explanation}
        maxLength={2000}
        onChange={(event) => setValues({ ...values, explanation: event.target.value })}
      />
      <div className="flex flex-wrap gap-3">
        <Button type="submit" fullWidth={false} isLoading={save.isPending}>
          Save as a new version
        </Button>
        <Button variant="transparent" border="solid" fullWidth={false} onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
};

const Details = ({ question }: { question: BankQuestion }) => {
  const [editing, setEditing] = useState(false);
  const act = useMutation({
    mutationFn: (kind: 'approve' | 'retire') =>
      apiPost<BankQuestion>(API_ROUTES.admin.questionBank[kind](question.question_id), {}),
    onSettled: refresh,
  });
  const criteria =
    (question.rubric?.criteria as { id: string; description: string; points: number }[]) ?? [];

  return (
    <div className="flex flex-col gap-8">
      <div className="flex flex-wrap items-center gap-3">
        <QuestionStatus status={question.status} />
        <span className="text-[14px] text-fg-muted">
          {`${question.skill_name} · ${question.subskill_name} · ${question.format.replace('_', ' ')} · ${question.difficulty} · version ${question.current_version}`}
        </span>
      </div>
      {act.isError && <Alert variant="error">{describeError(act.error)}</Alert>}
      {question.quality_issues.length > 0 && (
        <Alert variant="info">{`Quality check: ${question.quality_issues.join(', ')}`}</Alert>
      )}
      {editing ? (
        <Section title="Edit">
          <EditForm question={question} onDone={() => setEditing(false)} />
        </Section>
      ) : (
        <Section title="Question">
          <p className="text-[16px] whitespace-pre-wrap text-fg">{question.prompt}</p>
          {question.options.length > 0 && (
            <ol className="mt-4 flex list-decimal flex-col gap-1 pl-6 text-[15px]">
              {question.options.map((o) => (
                <li key={o.option_id} className={o.is_correct ? 'font-semibold text-fg' : ''}>
                  {o.text}
                  {o.is_correct && ' (right answer)'}
                </li>
              ))}
            </ol>
          )}
          {question.answer_key?.accepted != null && (
            <p className="mt-4 text-[15px]">
              {`Accepted answers: ${(question.answer_key.accepted as string[]).join(' | ')}`}
            </p>
          )}
          {criteria.length > 0 && (
            <ul className="mt-4 flex list-disc flex-col gap-1 pl-6 text-[15px]">
              {criteria.map((c) => (
                <li key={c.id}>{`${c.description} (${c.points} points)`}</li>
              ))}
            </ul>
          )}
          {question.explanation && (
            <p className="mt-4 text-[14px] text-fg-muted">{question.explanation}</p>
          )}
          <div className="mt-6 flex flex-wrap gap-3">
            <Button fullWidth={false} onClick={() => setEditing(true)}>
              Edit
            </Button>
            {question.status !== 'ACTIVE' && question.status !== 'RETIRED' && (
              <Button
                variant="transparent"
                border="solid"
                fullWidth={false}
                isLoading={act.isPending && act.variables === 'approve'}
                onClick={() => act.mutate('approve')}
              >
                Approve
              </Button>
            )}
            {question.status !== 'RETIRED' && (
              <Button
                variant="transparent"
                border="solid"
                fullWidth={false}
                isLoading={act.isPending && act.variables === 'retire'}
                onClick={() => act.mutate('retire')}
              >
                Retire
              </Button>
            )}
          </div>
        </Section>
      )}
      <Section title="How it performs">
        {question.stats ? (
          <div className="grid gap-4 sm:grid-cols-4">
            <Stat label="Served" value={String(question.stats.exposures)} />
            <Stat
              label="Answered right"
              value={
                question.stats.p_value != null
                  ? `${Math.round(question.stats.p_value * 100)}%`
                  : '—'
              }
            />
            <Stat
              label="Separates strong from weak"
              value={
                question.stats.point_biserial != null
                  ? question.stats.point_biserial.toFixed(2)
                  : '—'
              }
            />
            <Stat
              label="Answers suggest"
              value={question.stats.calibrated_difficulty ?? 'Too few answers'}
            />
          </div>
        ) : (
          <p className="text-[15px] text-fg-muted">
            No answers counted yet. Figures are worked out once a day.
          </p>
        )}
      </Section>
      <Section title="Versions">
        <ul className="flex flex-col gap-1 text-[14px]">
          {question.versions.map((v) => (
            <li key={v.version_no}>
              {`Version ${v.version_no} · ${formatDate(v.created_at, { withTime: true })}${v.created_by ? ` · ${v.created_by}` : ''}`}
            </li>
          ))}
        </ul>
      </Section>
    </div>
  );
};

export const QuestionDetail = () => {
  const questionId = Number(useParams().questionId);
  const question = useQuery({
    ...adminQueries.bankQuestion(questionId),
    enabled: Number.isInteger(questionId) && questionId > 0,
  });
  return (
    <div className="flex max-w-[900px] flex-col gap-6">
      <Link to="/question-bank" className="text-[14px] text-brand underline">
        Back to the question bank
      </Link>
      <h1 className="font-heading text-[28px] font-bold text-fg">{`Question ${questionId}`}</h1>
      <QueryState query={question} loadingTitle="Loading the question">
        {(data) => <Details question={data} />}
      </QueryState>
    </div>
  );
};
