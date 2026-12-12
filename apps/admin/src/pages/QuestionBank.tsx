import { useState } from 'react';
import { Link } from 'react-router-dom';
import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query';
import {
  API_ROUTES,
  describeError,
  type BankFillQueued,
  type BankFillRequest,
  type BankQuestionRow,
  type BankSkill,
} from '@careerline/shared';
import { BANK_LEVELS, bankFillSchema, type BankFillValues } from '@careerline/validation';
import { Alert } from '@careerline/ui/Alert';
import { Badge } from '@careerline/ui/Badge';
import { Button } from '@careerline/ui/Button';
import { Checkbox } from '@careerline/ui/Checkbox';
import { QueryState } from '@careerline/ui/PageState';
import { Section } from '@careerline/ui/Section';
import { Select } from '@careerline/ui/Select';
import { Table, type TableColumn } from '@careerline/ui/Table';
import { TextField } from '@careerline/ui/TextField';
import { BANK_PAGE_SIZE, adminKeys, adminQueries, apiPost, type BankFilters } from '../lib/api';
import { queryClient } from '../lib/queryClient';
import { QuestionStatus } from '../components/QuestionStatus';

const STATUSES = [
  { value: '', label: 'Any status' },
  { value: 'ACTIVE', label: 'Active' },
  { value: 'DRAFT', label: 'Draft' },
  { value: 'NEEDS_REVIEW', label: 'Needs review' },
  { value: 'RETIRED', label: 'Retired' },
];

const FillForm = ({ skill, onDone }: { skill: BankSkill; onDone: () => void }) => {
  const formats = useQuery(adminQueries.bankFormats());
  const [values, setValues] = useState<BankFillValues>({
    count: 10,
    formats: ['single_choice'],
    levels: ['MID'],
    instructions: '',
  });
  const [problem, setProblem] = useState<string>();
  const fill = useMutation({
    mutationFn: (body: BankFillRequest) =>
      apiPost<BankFillQueued>(API_ROUTES.admin.questionBank.fill(skill.skill_id), body),
  });

  const toggle = <T extends string>(list: readonly T[], value: T) =>
    list.includes(value) ? list.filter((v) => v !== value) : [...list, value];

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    const parsed = bankFillSchema.safeParse(values);
    if (!parsed.success) {
      setProblem(parsed.error.issues[0]?.message);
      return;
    }
    setProblem(undefined);
    fill.mutate({
      count: parsed.data.count,
      formats: parsed.data.formats,
      levels: parsed.data.levels,
      instructions: parsed.data.instructions || null,
    });
  };

  if (fill.isSuccess) {
    return (
      <div className="flex flex-col gap-4">
        <Alert variant="success">
          {`${fill.data.count} questions for ${skill.skill_name} are being written. They arrive as drafts: approve each one before it is used.`}
        </Alert>
        <Button fullWidth={false} className="self-start" onClick={onDone}>
          Done
        </Button>
      </div>
    );
  }

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      {problem && <Alert variant="error">{problem}</Alert>}
      {fill.isError && <Alert variant="error">{describeError(fill.error)}</Alert>}
      <TextField
        label="How many questions"
        type="number"
        min={1}
        max={40}
        value={String(values.count)}
        onChange={(event) => setValues({ ...values, count: Number(event.target.value) })}
      />
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-[14px] font-semibold text-fg">Formats</legend>
        {(formats.data ?? [])
          .filter((f) => f.enabled)
          .map((f) => (
            <Checkbox
              key={f.key}
              label={f.label}
              checked={values.formats.includes(f.key)}
              onChange={() => setValues({ ...values, formats: toggle(values.formats, f.key) })}
            />
          ))}
      </fieldset>
      <fieldset className="flex flex-col gap-2">
        <legend className="mb-1 text-[14px] font-semibold text-fg">Levels</legend>
        {BANK_LEVELS.map((level) => (
          <Checkbox
            key={level}
            label={level.charAt(0) + level.slice(1).toLowerCase()}
            checked={values.levels.includes(level)}
            onChange={() => setValues({ ...values, levels: toggle(values.levels, level) })}
          />
        ))}
      </fieldset>
      <TextField
        label="Instructions for the AI (optional)"
        value={values.instructions}
        maxLength={1000}
        onChange={(event) => setValues({ ...values, instructions: event.target.value })}
      />
      <div className="flex flex-wrap gap-3">
        <Button type="submit" fullWidth={false} isLoading={fill.isPending}>
          Write the questions
        </Button>
        <Button variant="transparent" border="solid" fullWidth={false} onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
};

export const QuestionBank = () => {
  const skills = useQuery(adminQueries.bankSkills());
  const formats = useQuery(adminQueries.bankFormats());
  const [filters, setFilters] = useState<BankFilters>({ offset: 0 });
  const [search, setSearch] = useState('');
  const [filling, setFilling] = useState<BankSkill>();
  const page = useQuery({
    ...adminQueries.bankQuestions(filters),
    placeholderData: keepPreviousData,
  });

  const skillColumns: readonly TableColumn<BankSkill>[] = [
    { key: 'name', header: 'Skill', render: (s) => s.skill_name },
    { key: 'active', header: 'Active', render: (s) => s.by_status.ACTIVE ?? 0 },
    { key: 'draft', header: 'Drafts', render: (s) => s.by_status.DRAFT ?? 0 },
    { key: 'review', header: 'Needs review', render: (s) => s.by_status.NEEDS_REVIEW ?? 0 },
    {
      key: 'ready',
      header: 'Adaptive test',
      render: (s) =>
        s.testable ? (
          <Badge status="success">Ready</Badge>
        ) : (
          <Badge status="error">{`Short at ${Object.keys(s.short_levels).length} levels`}</Badge>
        ),
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (s) => (
        <Button
          variant="transparent"
          border="solid"
          fullWidth={false}
          className="h-9 text-[14px]"
          aria-label={`Write questions for ${s.skill_name}`}
          onClick={() => setFilling(s)}
        >
          Write questions
        </Button>
      ),
    },
  ];

  const questionColumns: readonly TableColumn<BankQuestionRow>[] = [
    {
      key: 'prompt',
      header: 'Question',
      render: (q) => (
        <Link to={`/question-bank/${q.question_id}`} className="text-brand underline">
          {q.prompt.length > 90 ? `${q.prompt.slice(0, 90)}…` : q.prompt}
        </Link>
      ),
    },
    { key: 'skill', header: 'Skill', render: (q) => `${q.skill_name} · ${q.subskill_name}` },
    { key: 'format', header: 'Format', render: (q) => q.format.replace('_', ' ') },
    { key: 'level', header: 'Level', render: (q) => q.difficulty },
    { key: 'status', header: 'Status', render: (q) => <QuestionStatus status={q.status} /> },
    {
      key: 'source',
      header: 'Source',
      render: (q) => (q.organisation_id ? `Organisation ${q.organisation_id}` : q.source),
    },
    {
      key: 'p',
      header: 'Answered right',
      render: (q) =>
        q.stats?.p_value != null
          ? `${Math.round(q.stats.p_value * 100)}% of ${q.stats.answered}`
          : '—',
    },
  ];

  const apply = (event: React.FormEvent) => {
    event.preventDefault();
    setFilters({ ...filters, offset: 0, search: search.trim() || undefined });
  };

  return (
    <div className="flex max-w-[1200px] flex-col gap-8">
      <header className="flex flex-col gap-2">
        <h1 className="font-heading text-[28px] font-bold text-fg">Question bank</h1>
        <p className="max-w-[70ch] text-[15px] text-fg-muted">
          Every question CareerLine serves comes from here. AI-written questions arrive as drafts
          and are used only once approved; organisations’ own questions stay private to them. An
          edit adds a version, so past attempts keep what they were shown.
        </p>
      </header>

      {filling && (
        <Section title={`Write questions for ${filling.skill_name}`}>
          <FillForm
            skill={filling}
            onDone={() => {
              setFilling(undefined);
              void queryClient.invalidateQueries({ queryKey: adminKeys.bank });
            }}
          />
        </Section>
      )}

      <Section title="Skills">
        <QueryState query={skills} loadingTitle="Loading the skills">
          {(list) => (
            <Table
              caption="Skills in the bank"
              columns={skillColumns}
              rows={list}
              getRowKey={(s) => String(s.skill_id)}
              empty="No skills yet."
            />
          )}
        </QueryState>
      </Section>

      <Section title="Questions">
        <form
          onSubmit={apply}
          className="mb-4 grid gap-4 sm:grid-cols-[1fr_180px_180px_180px_auto] sm:items-end"
        >
          <TextField
            label="Words in the question"
            value={search}
            onChange={(event) => setSearch(event.target.value)}
          />
          <Select
            label="Skill"
            value={filters.skillId ? String(filters.skillId) : ''}
            options={[
              { value: '', label: 'Every skill' },
              ...(skills.data ?? []).map((s) => ({
                value: String(s.skill_id),
                label: s.skill_name,
              })),
            ]}
            onChange={(event) =>
              setFilters({
                ...filters,
                offset: 0,
                skillId: event.target.value ? Number(event.target.value) : undefined,
              })
            }
          />
          <Select
            label="Format"
            value={filters.format ?? ''}
            options={[
              { value: '', label: 'Any format' },
              ...(formats.data ?? []).map((f) => ({ value: f.key, label: f.label })),
            ]}
            onChange={(event) =>
              setFilters({ ...filters, offset: 0, format: event.target.value || undefined })
            }
          />
          <Select
            label="Status"
            value={filters.status ?? ''}
            options={STATUSES}
            onChange={(event) =>
              setFilters({ ...filters, offset: 0, status: event.target.value || undefined })
            }
          />
          <Button type="submit" fullWidth={false} className="h-11">
            Filter
          </Button>
        </form>
        <QueryState query={page} loadingTitle="Loading the questions">
          {({ items, total, offset }) => (
            <div className="flex flex-col gap-4">
              <Table
                caption="Questions"
                columns={questionColumns}
                rows={items}
                getRowKey={(q) => String(q.question_id)}
                empty="No questions match."
              />
              {total > BANK_PAGE_SIZE && (
                <nav aria-label="Pages" className="flex items-center gap-3">
                  <Button
                    variant="transparent"
                    border="solid"
                    fullWidth={false}
                    disabled={offset === 0}
                    onClick={() =>
                      setFilters({ ...filters, offset: Math.max(0, offset - BANK_PAGE_SIZE) })
                    }
                  >
                    Previous
                  </Button>
                  <span className="text-[14px] text-fg-muted">
                    {`${offset + 1}–${Math.min(offset + BANK_PAGE_SIZE, total)} of ${total}`}
                  </span>
                  <Button
                    variant="transparent"
                    border="solid"
                    fullWidth={false}
                    disabled={offset + BANK_PAGE_SIZE >= total}
                    onClick={() => setFilters({ ...filters, offset: offset + BANK_PAGE_SIZE })}
                  >
                    Next
                  </Button>
                </nav>
              )}
            </div>
          )}
        </QueryState>
      </Section>
    </div>
  );
};
