import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { describeError, formatDate, type Referral } from '@careerline/shared';
import { Alert } from '@careerline/ui/Alert';
import { Button } from '@careerline/ui/Button';
import { QueryState } from '@careerline/ui/PageState';
import { Section } from '@careerline/ui/Section';
import { referralQueries, useCreateReferral } from '../api/referrals';

const CopyLink = ({ link }: { link: Referral }) => {
  const [copy, setCopy] = useState<'idle' | 'copied' | 'failed'>('idle');
  const copyLink = async () => {
    try {
      await navigator.clipboard.writeText(link.url);
      setCopy('copied');
    } catch {
      // Some browsers refuse clipboard access; the link is selected on focus instead
      setCopy('failed');
    }
  };

  return (
    <li className="flex flex-col gap-2 border-b border-slate-100 py-3 last:border-0 sm:flex-row sm:flex-wrap sm:items-center">
      <input
        readOnly
        value={link.url}
        aria-label="Referral link"
        onFocus={(event) => event.currentTarget.select()}
        className="min-w-0 flex-1 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-sm text-slate-800"
      />
      <span className="text-sm text-slate-600 sm:w-40">
        {link.signed_up && link.signed_up_at
          ? `Joined ${formatDate(link.signed_up_at)}`
          : 'Not used yet'}
      </span>
      {!link.signed_up && (
        <Button variant="secondary" fullWidth={false} onClick={copyLink}>
          {copy === 'copied' ? 'Copied' : 'Copy'}
        </Button>
      )}
      {copy === 'failed' && (
        <p role="status" className="text-sm text-slate-600 sm:basis-full">
          Your browser didn’t allow copying. Select the link and copy it yourself.
        </p>
      )}
    </li>
  );
};

// Settings: links that invite someone to CareerLine. Each link works for one sign-up.
export const ReferralLinks = () => {
  const links = useQuery(referralQueries.mine());
  const create = useCreateReferral();

  return (
    <Section title="Invite someone to CareerLine">
      <p className="text-[15px] text-slate-600">
        Share a link. When someone makes an account with it, you’ll see it here. Each link works
        once.
      </p>
      {create.isError && <Alert variant="error">{describeError(create.error)}</Alert>}
      <Button
        fullWidth={false}
        className="self-start"
        isLoading={create.isPending}
        onClick={() => create.mutate({})}
      >
        Make a new link
      </Button>
      <QueryState query={links} loadingTitle="Loading your links">
        {(list) =>
          list.length === 0 ? null : (
            <ul className="flex flex-col">
              {list.map((link) => (
                <CopyLink key={link.code} link={link} />
              ))}
            </ul>
          )
        }
      </QueryState>
    </Section>
  );
};
