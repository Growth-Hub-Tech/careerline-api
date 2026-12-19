import { render, screen, within } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClientProvider } from '@tanstack/react-query';
import { createMemoryRouter, RouterProvider } from 'react-router-dom';
import { queryClient } from '../lib/queryClient';
import { routes } from '../routes';
import { fakeApi } from '../test/server';

const ADMIN = {
  email: 'ops@example.com',
  role: 'superadmin',
  last_login_at: null,
  must_change_password: false,
};
const FORMATS = [
  {
    key: 'single_choice',
    label: 'Single choice',
    enabled: true,
    strategy: 'exact_choice',
    objective: true,
  },
  {
    key: 'short_text',
    label: 'Short answer',
    enabled: true,
    strategy: 'normalised_text',
    objective: true,
  },
  { key: 'file_upload', label: 'File upload', enabled: false, strategy: 'none', objective: false },
];
const SKILL = {
  skill_id: 4,
  skill_name: 'SQL',
  by_status: { ACTIVE: 12, DRAFT: 3 },
  by_format: { single_choice: 12 },
  testable: false,
  short_levels: { MID: 3 },
};
const ROW = {
  question_id: 77,
  skill_id: 4,
  skill_name: 'SQL',
  subskill_id: 9,
  subskill_name: 'Joins',
  format: 'single_choice',
  difficulty: 'MID',
  status: 'DRAFT',
  source: 'ai',
  organisation_id: null,
  prompt: 'Which join keeps every row of the left table?',
  current_version: 1,
  quality_issues: [],
  stats: null,
};
const DETAIL = {
  ...ROW,
  options: [
    { option_id: 1, text: 'INNER JOIN', is_correct: false },
    { option_id: 2, text: 'LEFT JOIN', is_correct: true },
    { option_id: 3, text: 'CROSS JOIN', is_correct: false },
  ],
  answer_key: null,
  rubric: null,
  response_schema: null,
  explanation: 'A left join keeps the left rows.',
  learning_objective: null,
  generation_meta: null,
  versions: [
    { version_no: 1, digest: 'x', created_by: 'admin:1', created_at: '2026-12-12T09:00:00Z' },
  ],
};

const open = (path: string) =>
  render(
    <QueryClientProvider client={queryClient}>
      <RouterProvider router={createMemoryRouter(routes, { initialEntries: [path] })} />
    </QueryClientProvider>,
  );

afterEach(() => {
  queryClient.clear();
  vi.unstubAllGlobals();
});

describe('the question bank pages', () => {
  it('lists skills and questions, and queues AI drafts for a skill', async () => {
    const calls = fakeApi({
      'GET /admin/me': () => ({ data: ADMIN }),
      'GET /admin/question-bank/formats': () => ({ data: FORMATS }),
      'GET /admin/question-bank/skills': () => ({ data: [SKILL] }),
      'GET /admin/question-bank/questions': () => ({
        data: { items: [ROW], total: 1, limit: 50, offset: 0 },
      }),
      'POST /admin/question-bank/skills/4/fill': (body) => ({
        status: 202,
        data: {
          skill_id: 4,
          count: (body as { count: number }).count,
          job_id: 5,
          status: 'queued',
        },
      }),
    });
    open('/question-bank');

    const questions = await screen.findByRole('table', { name: 'Questions' });
    expect(within(questions).getByRole('link', { name: ROW.prompt })).toHaveAttribute(
      'href',
      '/question-bank/77',
    );
    const skills = screen.getByRole('table', { name: 'Skills in the bank' });
    expect(within(skills).getByText('Short at 1 levels')).toBeInTheDocument();

    await userEvent.click(screen.getByRole('button', { name: 'Write questions for SQL' }));
    // switched-off formats are not offered
    expect(screen.queryByLabelText('File upload')).not.toBeInTheDocument();
    await userEvent.click(await screen.findByLabelText('Short answer'));
    await userEvent.click(screen.getByRole('button', { name: 'Write the questions' }));

    expect(await screen.findByText(/are being written/)).toBeInTheDocument();
    expect(calls.find((c) => c.method === 'POST')?.body).toEqual({
      count: 10,
      formats: ['single_choice', 'short_text'],
      levels: ['MID'],
      instructions: null,
    });
  });

  it('edits a question as a new version and approves it', async () => {
    let question = DETAIL;
    const calls = fakeApi({
      'GET /admin/me': () => ({ data: ADMIN }),
      'GET /admin/question-bank/questions/77': () => ({ data: question }),
      'PATCH /admin/question-bank/questions/77': () => {
        question = { ...question, current_version: 2 };
        return { data: question };
      },
      'POST /admin/question-bank/questions/77/approve': () => {
        question = { ...question, status: 'ACTIVE' };
        return { data: question };
      },
    });
    open('/question-bank/77');

    expect(await screen.findByText('LEFT JOIN (right answer)')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Edit' }));
    const prompt = screen.getByLabelText('Question');
    await userEvent.clear(prompt);
    await userEvent.type(prompt, 'Which join keeps all left rows?');
    await userEvent.click(screen.getByRole('button', { name: 'Save as a new version' }));

    expect(await screen.findByText(/version 2/)).toBeInTheDocument();
    expect(calls.find((c) => c.method === 'PATCH')?.body).toEqual({
      prompt: 'Which join keeps all left rows?',
      explanation: 'A left join keeps the left rows.',
      options: ['INNER JOIN', 'LEFT JOIN', 'CROSS JOIN'],
      correct: [1],
    });

    await userEvent.click(screen.getByRole('button', { name: 'Approve' }));
    expect(await screen.findByText('Active')).toBeInTheDocument();
    expect(screen.queryByRole('button', { name: 'Approve' })).not.toBeInTheDocument();
  });

  it('shows why an approval was refused', async () => {
    fakeApi({
      'GET /admin/me': () => ({ data: ADMIN }),
      'GET /admin/question-bank/questions/77': () => ({ data: DETAIL }),
      'POST /admin/question-bank/questions/77/approve': () => ({
        status: 409,
        error: { code: 'conflict', message: 'Question 77 cannot be approved: duplicate_option' },
      }),
    });
    open('/question-bank/77');

    await userEvent.click(await screen.findByRole('button', { name: 'Approve' }));
    expect(
      await screen.findByText('Question 77 cannot be approved: duplicate_option'),
    ).toBeInTheDocument();
  });
});
