import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { MemoryRouter, Route, Routes } from 'react-router-dom';
import { saveIntakeProgress } from '../lib/beginner/intakeProgress';
import { AssessmentStart } from './AssessmentStart';

const setup = () =>
  render(
    <MemoryRouter initialEntries={['/assessment/start']}>
      <Routes>
        <Route path="/assessment/start" element={<AssessmentStart />} />
        <Route path="/assessment" element={<h1>Questionnaire</h1>} />
      </Routes>
    </MemoryRouter>,
  );

describe('AssessmentStart', () => {
  beforeEach(() => window.localStorage.clear());

  it('explains what the test covers', () => {
    setup();

    expect(screen.getByRole('heading', { level: 1, name: 'Start your test' })).toBeInTheDocument();
    expect(
      screen.getByText(
        'Your test is a series of questions about your personality, future goals, time availability and financial capacity.',
      ),
    ).toBeInTheDocument();
  });

  it('opens the questionnaire', async () => {
    setup();

    await userEvent.click(screen.getByRole('button', { name: 'Start Test' }));

    expect(screen.getByRole('heading', { level: 1, name: 'Questionnaire' })).toBeInTheDocument();
  });

  it('offers to continue unfinished answers', () => {
    saveIntakeProgress({ version: 'v1', index: 2, answers: { q1: ['a'] } });
    setup();

    expect(screen.getByRole('button', { name: 'Continue Test' })).toBeInTheDocument();
    expect(
      screen.getByText(
        'You don’t need to finish everything in one go. You can always come back to continue where you stopped.',
      ),
    ).toBeInTheDocument();
  });

  it('leads back to the dashboard', () => {
    setup();

    expect(screen.getByRole('link', { name: 'Go to my Dashboard' })).toHaveAttribute(
      'href',
      '/dashboard',
    );
  });
});
