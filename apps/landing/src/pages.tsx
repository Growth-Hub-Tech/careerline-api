import type { ReactNode } from 'react';
import { AUDIENCES, type AudienceKey } from './content/audiences';
import { AudiencePage } from './pages/AudiencePage';
import { Contact } from './pages/Contact';
import { Help } from './pages/Help';
import { Home } from './pages/Home';
import { HowItWorks } from './pages/HowItWorks';
import { PrivacyPolicy, Terms } from './pages/Legal';

export interface LandingPage {
  readonly path: string;
  readonly title: string;
  readonly description: string;
  /** Marketing pages send signed-in visitors to their dashboard; help and legal pages never do */
  readonly marketing: boolean;
  readonly render: () => ReactNode;
}

// Where a signed-in visitor goes instead of a marketing page (the website picks their dashboard)
export const SIGNED_IN_HOME = '/dashboard';

const SITE = 'CareerLine AI';

const audiencePage = (key: AudienceKey): LandingPage => {
  const audience = AUDIENCES.find((item) => item.key === key);
  if (!audience) throw new Error(`No audience ${key}`);
  return {
    path: audience.path,
    title: `${audience.title} · ${SITE}`,
    description: audience.intro,
    marketing: true,
    render: () => <AudiencePage audience={key} />,
  };
};

// Every landing page. apps/web/netlify.toml redirects exactly these paths to the landing site:
// keep the two lists the same (a test checks it).
export const PAGES: readonly LandingPage[] = [
  {
    path: '/',
    title: SITE,
    description:
      'Find the tech career that fits you, test your skills against a clear standard, and see what to do next.',
    marketing: true,
    render: () => <Home />,
  },
  {
    path: '/how-it-works',
    title: `How it works · ${SITE}`,
    description:
      'How CareerLine works for individuals, organisations and recruiters: tests, levels, reports and next steps.',
    marketing: true,
    render: () => <HowItWorks />,
  },
  audiencePage('individuals'),
  audiencePage('organizations'),
  audiencePage('recruiters'),
  {
    path: '/help',
    title: `Help Center · ${SITE}`,
    description:
      'Answers to common questions about accounts, tests, results, payments and privacy.',
    marketing: false,
    render: () => <Help />,
  },
  {
    path: '/privacy',
    title: `Privacy policy · ${SITE}`,
    description: 'What CareerLine collects, why, how long it keeps it, and your rights.',
    marketing: false,
    render: () => <PrivacyPolicy />,
  },
  {
    path: '/terms',
    title: `Terms of use · ${SITE}`,
    description: 'The terms for using CareerLine.',
    marketing: false,
    render: () => <Terms />,
  },
  {
    path: '/contact',
    title: `Contact us · ${SITE}`,
    description: 'Reach the CareerLine team directly.',
    marketing: false,
    render: () => <Contact />,
  },
];

export const pageFor = (path: string) => PAGES.find((page) => page.path === path);
