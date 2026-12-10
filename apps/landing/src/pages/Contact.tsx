import { ContactChannels } from '@careerline/ui/ContactChannels';
import { config } from '../config';

export const Contact = () => (
  <section className="w-full bg-[#f7f7fb] py-20">
    <div className="mx-auto flex w-full max-w-7xl flex-col gap-10 px-5 sm:px-6 lg:px-8">
      <div>
        <h1 className="font-heading text-[32px] leading-tight font-bold tracking-tight text-[#1f2a44]">
          Contact us
        </h1>
        <p className="mt-3 max-w-[56ch] text-[15px] leading-relaxed text-[#6b7280]">
          Questions about tests, audits, more seats or a quote for your organisation? Reach the
          CareerLine team directly.
        </p>
      </div>
      <ContactChannels contact={config.contact} />
    </div>
  </section>
);
