import { render, screen } from '@testing-library/react';
import { Skeleton } from './Skeleton';

describe('Skeleton', () => {
  it('is hidden from assistive technology', () => {
    render(<Skeleton className="h-8 w-32" />);

    const skeleton = screen.getByTestId('skeleton');
    expect(skeleton).toHaveAttribute('aria-hidden', 'true');
    expect(skeleton).toHaveClass('h-8', 'w-32');
  });

  it('draws text lines with a shorter last line', () => {
    render(<Skeleton lines={3} />);

    const lines = screen.getByTestId('skeleton').children;
    expect(lines).toHaveLength(3);
    expect(lines[2]).toHaveClass('w-2/3');
  });
});
