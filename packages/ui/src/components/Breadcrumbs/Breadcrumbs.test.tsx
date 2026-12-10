import { render, screen } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { Breadcrumbs } from './Breadcrumbs';

describe('Breadcrumbs', () => {
  it('links the parents and marks the current page', () => {
    render(
      <MemoryRouter>
        <Breadcrumbs
          items={[
            { label: 'Assessments', to: '/organisation/assessments' },
            { label: 'Frontend engineer' },
          ]}
        />
      </MemoryRouter>,
    );

    expect(screen.getByRole('navigation', { name: 'Breadcrumb' })).toBeInTheDocument();
    expect(screen.getByRole('link', { name: 'Assessments' })).toHaveAttribute(
      'href',
      '/organisation/assessments',
    );
    expect(screen.getByText('Frontend engineer')).toHaveAttribute('aria-current', 'page');
  });
});
