import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { API_ROUTES, type LearningPath, type LearningProgress } from '@careerline/shared';
import { apiGet, apiPatch } from '../../../lib/api';
import { LearningPathDetail } from './LearningPathDetail';

vi.mock('../../../lib/api', async (importOriginal) => ({
  ...(await importOriginal<typeof import('../../../lib/api')>()),
  apiGet: vi.fn(),
  apiPatch: vi.fn(),
}));

const ITEM: LearningPath['items'][number] = {
  item_id: 5,
  subskill_id: 3,
  subskill_name: 'Lists',
  priority: 1,
  kind: 'foundation',
  score_at_start: 20,
  objectives: ['Explain slicing'],
  topics: ['List slicing'],
  exercises: ['Slice ten lists'],
  project: 'A to-do list app',
  checkpoint: 'Slice without looking it up',
  source: 'ai',
  done: false,
  done_at: null,
};

const PATH: LearningPath = {
  path_id: 9,
  skill_id: 1,
  skill_name: 'Python',
  test_id: 201,
  source_result_id: 77,
  current_level: 'JUNIOR',
  target_level: 'MID',
  score_at_start: 40,
  status: 'active',
  items_total: 1,
  items_done: 0,
  reassess_after: '2027-01-01T00:00:00Z',
  ready_to_reassess: false,
  reassessment_result_id: null,
  reassessment_score: null,
  score_change: null,
  created_at: '2026-12-18T00:00:00Z',
  completed_at: null,
  items: [ITEM],
};

const PROGRESS: LearningProgress = {
  skill_id: 1,
  skill_name: 'Python',
  results: [
    {
      result_id: 70,
      level: 'BEGINNER',
      percentage_score: 30,
      completed_at: '2026-11-01T00:00:00Z',
    },
    { result_id: 77, level: 'JUNIOR', percentage_score: 40, completed_at: '2026-12-18T00:00:00Z' },
  ],
  paths: [],
  score_change: 10,
  trend: 'improving',
};

const setup = () => {
  vi.mocked(apiGet).mockImplementation((path: string) =>
    Promise.resolve(path === API_ROUTES.learning.progress ? PROGRESS : PATH),
  );
  render(
    <QueryClientProvider client={new QueryClient()}>
      <MemoryRouter initialEntries={['/learning/9']}>
        <Routes>
          <Route path="/learning/:pathId" element={<LearningPathDetail />} />
        </Routes>
      </MemoryRouter>
    </QueryClientProvider>,
  );
};

describe('LearningPathDetail', () => {
  beforeEach(() => {
    vi.mocked(apiGet).mockReset();
    vi.mocked(apiPatch).mockReset();
  });

  it('shows each weakness with its plan, and the progress over time', async () => {
    setup();
    expect(
      await screen.findByRole('heading', { name: 'Python learning path' }),
    ).toBeInTheDocument();
    expect(screen.getByRole('heading', { name: 'Lists' })).toBeInTheDocument();
    expect(screen.getByText('Foundations first · 20% on the test')).toBeInTheDocument();
    expect(screen.getByText('List slicing')).toBeInTheDocument();
    expect(screen.getByText('Slice ten lists')).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Retake the test' })).toHaveAttribute(
      'href',
      '/tests/201',
    );
    expect(
      await screen.findByText('Your score is going up. +10 points since your first test.'),
    ).toBeInTheDocument();
  });

  it('marks an item done through the API', async () => {
    vi.mocked(apiPatch).mockResolvedValue({
      ...PATH,
      items_done: 1,
      ready_to_reassess: true,
      items: [{ ...ITEM, done: true, done_at: '2026-12-19T00:00:00Z' }],
    });
    setup();
    await userEvent.click(await screen.findByRole('checkbox', { name: 'Mark as done' }));
    expect(apiPatch).toHaveBeenCalledWith(API_ROUTES.learning.item(9, 5), { done: true });
    expect(await screen.findByText('You are ready to measure your progress.')).toBeInTheDocument();
  });
});
