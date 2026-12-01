import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { TestLayout } from './TestLayout';

const setup = (skills?: string[]) =>
  render(
    <MemoryRouter>
      <TestLayout title="Frontend Development" skills={skills}>
        <p>Question area</p>
      </TestLayout>
    </MemoryRouter>,
  );

describe('TestLayout', () => {
  it('names the test and shows the question area', () => {
    setup();

    expect(
      screen.getByRole('heading', { level: 1, name: 'Frontend Development' }),
    ).toBeInTheDocument();
    expect(screen.getByText('Question area')).toBeInTheDocument();
  });

  it('lists the skills the test covers', () => {
    setup(['HTML', 'CSS']);

    const list = screen.getByRole('list', { name: 'Skills in this test' });
    expect(list).toHaveTextContent('HTML');
    expect(list).toHaveTextContent('CSS');
  });

  it('leaves the list out when there are no skills', () => {
    setup();

    expect(screen.queryByRole('list')).not.toBeInTheDocument();
  });

  it('leads back to the dashboard', () => {
    setup();

    expect(screen.getByRole('link', { name: 'Back To Dashboard' })).toHaveAttribute(
      'href',
      '/dashboard',
    );
  });
});
