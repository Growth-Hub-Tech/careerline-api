export interface LegalSection {
  readonly title: string;
  readonly paragraphs: readonly string[];
}

export const LEGAL_UPDATED = '2026-12-18';

// Retention periods here are checked against the code by apps/api/tests/test_privacy_policy.py
export const PRIVACY_SECTIONS: readonly LegalSection[] = [
  {
    title: 'Who we are and the law we follow',
    paragraphs: [
      'CareerLine AI controls the personal data described here. We handle it under the Nigeria Data Protection Act 2023 and, where it applies to you, the GDPR.',
      'Our lawful bases are the contract with you (running your tests and account), your consent (sharing and monitoring, which you can withdraw), and our legal duties (keeping financial records).',
    ],
  },
  {
    title: 'What we collect',
    paragraphs: [
      'Your account details: name, email address and phone number.',
      'Your answers to the beginner questionnaire, skill tests and organisation assessments, and the results we work out from them.',
      'Records of what you buy. Payments are handled by Paystack; we never see or store your card details.',
      'Basic technical records, such as when you signed in and a protected form of your IP address, to keep the service secure.',
      'CareerLine sends no email: notices and invitations appear in the app.',
    ],
  },
  {
    title: 'Candidates and organisation assessments',
    paragraphs: [
      'When an organisation invites you to an assessment, you see what it records and give your consent before you start. We keep the consent with its version and time.',
      'The organisation sees your answers, score and timings for its assessment, and nothing else from your account.',
      'If you cannot meet a requirement, such as fullscreen or a camera check, you can ask the organisation for an accommodation before you start.',
    ],
  },
  {
    title: 'Monitoring and camera access',
    paragraphs: [
      'While you take a monitored test, we record when you leave its tab or window, leave fullscreen, or copy, cut or paste, with your browser, operating system and screen size. You see a notice when this happens.',
      'A camera check only asks your browser whether a camera is available. Nothing is captured, recorded or sent from your camera or microphone.',
      'Monitoring records are evidence for a person to review, never an automatic decision. We delete them 365 days after they are recorded; the attempt keeps its review outcome.',
    ],
  },
  {
    title: 'Who can see your results',
    paragraphs: [
      'You can always see your own results.',
      'A recruiter or organisation sees a result only when you accept their invitation and agree to share it with them.',
      'A public result link shows only what the sharing page lists, and only after you turn it on. Turning it off withdraws the link for good.',
      'Recruiters can find your profile only if you turn on sharing with recruiters in your privacy centre. You can take that back at any time.',
      'We do not sell your data.',
    ],
  },
  {
    title: 'How long we keep it',
    paragraphs: [
      'We keep your account data while you have an account.',
      'A copy of your data that you download is deleted after 7 days.',
      'Records of expired sign-ins are deleted 30 days after they end.',
      'Assessment monitoring records are deleted after 365 days.',
      'Payments, invoices and credit records are kept as financial records for as long as the law requires.',
    ],
  },
  {
    title: 'Deleting your account',
    paragraphs: [
      'When you ask us to delete your account, we wait 30 days so you can change your mind, then erase your data.',
      "We erase your name, email, phone, consents and questionnaire answers. Test scores stay without anything that points back to you, so other people's comparisons do not change. Payment records stay, without your card.",
    ],
  },
  {
    title: 'When an organisation is deleted',
    paragraphs: [
      'Its name, profile, candidate list and staff roster are replaced with placeholders, its open invitations are withdrawn and its public result links stop working.',
      'People keep their own accounts, and candidates keep their attempts and results. Payments and invoices are kept as financial records.',
    ],
  },
  {
    title: 'Your rights',
    paragraphs: [
      'In your privacy centre you can download a copy of your data, change who can see your results, withdraw consents and delete your account. You can correct your details in your settings.',
      'For anything else about your data, contact us and we will reply. You can also complain to the Nigeria Data Protection Commission.',
    ],
  },
];

export const TERMS_SECTIONS: readonly LegalSection[] = [
  {
    title: 'Using CareerLine AI',
    paragraphs: [
      'You need an account to take tests. Keep your password private; you are responsible for what happens in your account.',
      'Give true details when you sign up, and take tests yourself without help from other people or tools.',
      'Do not copy or share test questions.',
    ],
  },
  {
    title: 'What results mean',
    paragraphs: [
      'Results and recommendations support decisions; they do not make them. Use them alongside interviews, work samples and other evidence.',
      'Programmes we recommend are run by Incubate or by partners. When a partner pays us for a referral, we say so next to the programme.',
    ],
  },
  {
    title: 'Payments and credits',
    paragraphs: [
      'Prices are shown before you pay. Payments are taken by Paystack.',
      'Credits are used when a test starts. Plans renew until you cancel; a cancelled plan stays active until the end of the period you paid for.',
      'If something went wrong with a payment, contact support with your payment reference.',
    ],
  },
  {
    title: 'Recruiters and organisations',
    paragraphs: [
      'Only send tests to people who expect them, and use results fairly and lawfully.',
      'A candidate or employee chooses whether to share a result. Do not ask them for results they have not shared.',
    ],
  },
  {
    title: 'Changes',
    paragraphs: [
      'We may update these terms. When we make an important change, we will tell you in the app before it applies.',
    ],
  },
];
