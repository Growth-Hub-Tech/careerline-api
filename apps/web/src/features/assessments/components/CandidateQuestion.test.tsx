import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import type { AssessmentAttemptQuestion } from '@careerline/shared';
import { CandidateQuestion } from './CandidateQuestion';

const question = (overrides: Partial<AssessmentAttemptQuestion>): AssessmentAttemptQuestion => ({
  question_id: 7,
  position: 1,
  skill_id: 1,
  format: 'long_text',
  prompt: 'Explain an inner join.',
  options: [],
  choose: null,
  fields: null,
  language: null,
  max_length: 10_000,
  ...overrides,
});

describe('CandidateQuestion', () => {
  it('saves a written answer when the field loses focus, not on every key', async () => {
    const onRespond = vi.fn();
    render(<CandidateQuestion question={question({})} onRespond={onRespond} />);
    await userEvent.type(screen.getByLabelText('Your answer'), 'Rows match');
    expect(onRespond).not.toHaveBeenCalled();
    await userEvent.tab();
    expect(onRespond).toHaveBeenCalledWith({ text: 'Rows match' });
  });

  it('asks for every field of a structured answer', async () => {
    const onRespond = vi.fn();
    render(
      <CandidateQuestion
        question={question({
          format: 'structured',
          fields: [
            { name: 'cause', label: 'Root cause' },
            { name: 'fix', label: 'Fix' },
          ],
        })}
        response={{ fields: { cause: 'A typo' } }}
        onRespond={onRespond}
      />,
    );
    expect(screen.getByLabelText('Root cause')).toHaveValue('A typo');
    await userEvent.type(screen.getByLabelText('Fix'), 'Rename it');
    await userEvent.tab();
    expect(onRespond).toHaveBeenCalledWith({ fields: { cause: 'A typo', fix: 'Rename it' } });
  });

  it('lets one option be chosen, and nothing in a preview', async () => {
    const onChoose = vi.fn();
    const choice = question({ format: 'single_choice', options: ['A', 'B'], choose: 'one' });
    const { rerender } = render(<CandidateQuestion question={choice} onChoose={onChoose} />);
    await userEvent.click(screen.getByLabelText('B'));
    expect(onChoose).toHaveBeenCalledWith([1]);
    rerender(<CandidateQuestion question={choice} />);
    expect(screen.getByLabelText('A')).toBeDisabled();
  });
});
