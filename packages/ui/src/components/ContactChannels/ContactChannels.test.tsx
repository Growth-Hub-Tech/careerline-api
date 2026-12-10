import { render, screen } from '@testing-library/react';
import { ContactChannels } from './ContactChannels';

const none = { email: '', phone: '', address: '' };

describe('ContactChannels', () => {
  it('lists the channels that are set, with no form', () => {
    render(
      <ContactChannels
        contact={{ ...none, email: 'hello@careerline.ng', phone: '+234 800 000 0000' }}
      />,
    );

    expect(screen.getByRole('link', { name: 'hello@careerline.ng' })).toHaveAttribute(
      'href',
      'mailto:hello@careerline.ng',
    );
    expect(screen.getByRole('link', { name: '+234 800 000 0000' })).toHaveAttribute(
      'href',
      'tel:+2348000000000',
    );
    expect(screen.queryByText('Office')).not.toBeInTheDocument();
    expect(screen.queryByRole('textbox')).not.toBeInTheDocument();
  });

  it('points to the Help Center while no contact details are set', () => {
    render(<ContactChannels contact={none} />);

    expect(screen.getByRole('link', { name: 'Help Center' })).toHaveAttribute('href', '/help');
    expect(screen.queryByRole('list')).not.toBeInTheDocument();
  });
});
