import type { ReactNode } from 'react';

// Signing in and replacing the temporary password: one card, centred, no navigation
export const AuthCard = ({ title, children }: { title: string; children: ReactNode }) => (
  <main className="flex min-h-dvh items-center justify-center bg-surface-muted px-5 py-10">
    <div className="flex w-full max-w-[420px] flex-col gap-6 rounded-2xl border border-line bg-surface p-8">
      <p className="text-[14px] font-semibold text-fg-muted">CareerLine Admin</p>
      <h1 className="font-heading text-[24px] font-bold text-fg">{title}</h1>
      {children}
    </div>
  </main>
);
