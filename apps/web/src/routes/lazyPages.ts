import { lazy } from 'react';

export const Pricing = lazy(() =>
  import('../pages/Pricing').then((page) => ({ default: page.Pricing })),
);
export const Credits = lazy(() =>
  import('../pages/Credits').then((page) => ({ default: page.Credits })),
);
export const PaymentCheck = lazy(() =>
  import('../pages/PaymentCheck').then((page) => ({ default: page.PaymentCheck })),
);
export const PrivacyCentre = lazy(() =>
  import('../pages/PrivacyCentre').then((page) => ({ default: page.PrivacyCentre })),
);
export const Billing = lazy(() =>
  import('../pages/Billing').then((page) => ({ default: page.Billing })),
);
export const Reports = lazy(() =>
  import('../pages/Reports').then((page) => ({ default: page.Reports })),
);
export const Report = lazy(() =>
  import('../pages/Report').then((page) => ({ default: page.Report })),
);
export const Invoice = lazy(() =>
  import('../pages/Invoice').then((page) => ({ default: page.Invoice })),
);
