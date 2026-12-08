import { render, screen } from '@testing-library/react';
import userEvent from '@testing-library/user-event';
import { QuestionCard } from './QuestionCard';

const OPTIONS = [
  { value: 'hands', label: 'Building or fixing something with my hands' },
  { value: 'learn', label: 'Reading or learning something new' },
  { value: 'people', label: 'Talking with people' },
];

const setup = (props: Partial<Parameters<typeof QuestionCard>[0]> = {}) => {
  const handlers = { onChange: vi.fn(), onNext: vi.fn(), onBack: vi.fn() };
  render(
    <QuestionCard
      answeredPercent={40}
      text="How do you prefer to spend a free hour?"
      options={OPTIONS}
      selected={[]}
      {...handlers}
      {...props}
    />,
  );
  return handlers;
};

describe('QuestionCard', () => {
  it('shows how much of the questionnaire is answered', () => {
    setup();

    expect(screen.getByText('40% of the questions answered')).toBeInTheDocument();
  });

  it('picks an option with its number key', async () => {
    const { onChange } = setup();

    await userEvent.keyboard('3');

    expect(onChange).toHaveBeenCalledWith(['people']);
  });

  it('ignores number keys with no option', async () => {
    const { onChange } = setup();

    await userEvent.keyboard('7');

    expect(onChange).not.toHaveBeenCalled();
  });

  it('shows the question as a level 2 heading', () => {
    setup();

    expect(
      screen.getByRole('heading', { level: 2, name: 'How do you prefer to spend a free hour?' }),
    ).toBeInTheDocument();
  });

  it('names the answer group from the question', () => {
    setup();

    expect(
      screen.getByRole('radiogroup', { name: 'How do you prefer to spend a free hour?' }),
    ).toBeInTheDocument();
  });

  it('renders every option as a radio', () => {
    setup();

    expect(screen.getAllByRole('radio')).toHaveLength(3);
  });

  it('reports the chosen answer', async () => {
    const { onChange } = setup();

    await userEvent.click(screen.getByRole('radio', { name: 'Talking with people' }));

    expect(onChange).toHaveBeenCalledWith(['people']);
  });

  it('selects when the option text is clicked', async () => {
    const { onChange } = setup();

    await userEvent.click(screen.getByText('Reading or learning something new'));

    expect(onChange).toHaveBeenCalledWith(['learn']);
  });

  it('shows the current answer as checked', () => {
    setup({ selected: ['learn'] });

    expect(screen.getByRole('radio', { name: 'Reading or learning something new' })).toBeChecked();
    expect(screen.getByRole('radio', { name: 'Talking with people' })).not.toBeChecked();
  });

  it('lets several answers be chosen when asked', async () => {
    const { onChange } = setup({ multiple: true, selected: ['hands'] });

    expect(screen.getAllByRole('checkbox')).toHaveLength(3);
    expect(screen.queryByRole('radio')).not.toBeInTheDocument();
    expect(screen.getByText('Select all that apply.')).toBeInTheDocument();
    await userEvent.click(screen.getByRole('checkbox', { name: 'Talking with people' }));

    expect(onChange).toHaveBeenCalledWith(['hands', 'people']);
  });

  it('takes an answer away when it is unticked', async () => {
    const { onChange } = setup({ multiple: true, selected: ['hands', 'people'] });

    await userEvent.click(screen.getByRole('checkbox', { name: 'Talking with people' }));

    expect(onChange).toHaveBeenCalledWith(['hands']);
  });

  it('disables Submit Answer until an answer is chosen', () => {
    setup();

    expect(screen.getByRole('button', { name: 'Submit Answer' })).toBeDisabled();
  });

  it('moves on with Submit Answer once answered', async () => {
    const { onNext } = setup({ selected: ['learn'] });

    await userEvent.click(screen.getByRole('button', { name: 'Submit Answer' }));

    expect(onNext).toHaveBeenCalledTimes(1);
  });

  it('goes back with Back', async () => {
    const { onBack } = setup();

    await userEvent.click(screen.getByRole('button', { name: 'Back' }));

    expect(onBack).toHaveBeenCalledTimes(1);
  });

  it('has no Back button on the first question', () => {
    setup({ onBack: undefined });

    expect(screen.queryByRole('button', { name: 'Back' })).not.toBeInTheDocument();
  });

  it('offers Generate Result instead of Submit Answer on the last question', async () => {
    const { onNext } = setup({ isLast: true, selected: ['learn'] });

    expect(screen.queryByRole('button', { name: 'Submit Answer' })).not.toBeInTheDocument();
    await userEvent.click(screen.getByRole('button', { name: 'Generate Result' }));

    expect(onNext).toHaveBeenCalledTimes(1);
  });

  it('keeps Generate Result disabled until the last question is answered', () => {
    setup({ isLast: true });

    expect(screen.getByRole('button', { name: 'Generate Result' })).toBeDisabled();
  });

  it('shows why the server rejected the answer and marks the choices', () => {
    setup({ error: 'Choose one of the listed options.' });

    expect(screen.getByRole('alert')).toHaveTextContent('Choose one of the listed options.');
    const group = screen.getByRole('radiogroup');
    expect(group).toHaveAttribute('aria-invalid', 'true');
    expect(group).toHaveAccessibleDescription('Choose one of the listed options.');
  });

  it('marks nothing when the answer is fine', () => {
    setup();

    expect(screen.queryByRole('alert')).not.toBeInTheDocument();
    expect(screen.getByRole('radiogroup')).not.toHaveAttribute('aria-invalid');
  });

  it('shows a scale as single choices in order', () => {
    setup({ scale: true });

    expect(
      screen.getByText('Choose the point on the scale that fits you best.'),
    ).toBeInTheDocument();
    expect(screen.getAllByRole('radio')).toHaveLength(3);
  });
});
