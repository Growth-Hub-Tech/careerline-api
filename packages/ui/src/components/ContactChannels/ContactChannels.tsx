import type { ReactNode } from 'react';
import { LuMail, LuMapPin, LuPhone } from 'react-icons/lu';

const ICON_SIZE = 18;

interface Channel {
  readonly icon: ReactNode;
  readonly label: string;
  readonly description: string;
  readonly value: string;
  /** Present for channels you can open directly; absent means read-only. */
  readonly href?: string;
}

export interface ContactDetails {
  readonly email: string;
  readonly phone: string;
  readonly address: string;
}

// A channel with no value set (each app's VITE_CONTACT_*) is left out rather than shown empty
const channels = ({ email, phone, address }: ContactDetails): readonly Channel[] => {
  const all: readonly Channel[] = [
    {
      icon: <LuMail size={ICON_SIZE} aria-hidden="true" />,
      label: 'Email',
      description: 'We reply within one working day.',
      value: email,
      href: `mailto:${email}`,
    },
    {
      icon: <LuPhone size={ICON_SIZE} aria-hidden="true" />,
      label: 'Phone',
      description: 'Monday to Friday, 8am to 5pm.',
      value: phone,
      // tel: links need clean digits, so spaces and punctuation come out
      href: `tel:${phone.replace(/[^\d+]/g, '')}`,
    },
    {
      icon: <LuMapPin size={ICON_SIZE} aria-hidden="true" />,
      label: 'Office',
      description: 'Visit us for anything that needs a room.',
      value: address,
    },
  ];
  return all.filter((channel) => channel.value !== '');
};

// The team's direct channels, on the contact page and the in-app support page
export const ContactChannels = ({ contact }: { readonly contact: ContactDetails }) => {
  const contactChannels = channels(contact);

  if (contactChannels.length === 0) {
    return (
      <p className="text-[15px] text-[#6b7280]">
        Our contact details will be listed here soon. Most questions are answered in the{' '}
        <a href="/help" className="font-medium text-[#4a3f8c] hover:underline">
          Help Center
        </a>
        .
      </p>
    );
  }

  return (
    <ul className="grid grid-cols-[repeat(auto-fit,minmax(15rem,1fr))] gap-4">
      {contactChannels.map(({ icon, label, description, value, href }) => (
        <li key={label} className="flex gap-4 rounded-xl border border-[#e6e7ee] bg-white p-5">
          <span className="mt-0.5 flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-[#4a3f8c]/10 text-[#4a3f8c]">
            {icon}
          </span>
          <div className="min-w-0">
            <p className="text-sm font-semibold text-[#1f2a44]">{label}</p>
            <p className="mt-0.5 text-sm text-[#6b7280]">{description}</p>
            {href ? (
              <a
                href={href}
                className="mt-1.5 inline-block text-sm font-medium break-words text-[#4a3f8c] hover:underline"
              >
                {value}
              </a>
            ) : (
              <p className="mt-1.5 text-sm font-medium text-[#1f2a44]">{value}</p>
            )}
          </div>
        </li>
      ))}
    </ul>
  );
};
