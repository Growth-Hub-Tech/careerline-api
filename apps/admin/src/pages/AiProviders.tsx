import { useState } from 'react';
import { keepPreviousData, useMutation, useQuery } from '@tanstack/react-query';
import {
  API_ROUTES,
  describeError,
  formatDate,
  type AIProviderCheck,
  type AIProviderStatus,
} from '@careerline/shared';
import { Alert } from '@careerline/ui/Alert';
import { Button } from '@careerline/ui/Button';
import { QueryState } from '@careerline/ui/PageState';
import { Section } from '@careerline/ui/Section';
import { StatusLabel } from '@careerline/ui/StatusLabel';
import { AiFailures } from '../components/AiFailures';
import { Pager } from '../components/Pager';
import { LIST_PAGE_SIZE, adminQueries, apiPost } from '../lib/api';

const when = (value: string | null) => (value ? formatDate(value, { withTime: true }) : 'Never');

const CheckResult = ({ check }: { check: AIProviderCheck }) =>
  check.ok ? (
    <Alert variant="success">
      {check.model} answered in {check.latency_ms} ms.
    </Alert>
  ) : (
    <Alert variant="error">
      {check.model} did not answer: {check.error}
    </Alert>
  );

const Provider = ({ provider }: { provider: AIProviderStatus }) => {
  const validate = useMutation({
    mutationFn: () => apiPost<AIProviderCheck>(API_ROUTES.admin.ai.validate(provider.key)),
  });
  return (
    <div className="flex flex-col gap-4 rounded-card border border-line bg-surface p-5">
      <div className="flex flex-wrap items-center justify-between gap-3">
        <h2 className="font-heading text-[18px] font-bold text-fg">{provider.key}</h2>
        <StatusLabel status={provider.configured ? 'success' : 'warning'}>
          {provider.configured ? 'Key set on the server' : 'No key on the server'}
        </StatusLabel>
      </div>
      <dl className="grid gap-x-6 gap-y-2 text-[15px] sm:grid-cols-[auto_1fr]">
        <dt className="text-fg-muted">Model</dt>
        <dd className="text-fg">{provider.default_model}</dd>
        <dt className="text-fg-muted">Fallback model</dt>
        <dd className="text-fg">{provider.fallback_model ?? 'None'}</dd>
        <dt className="text-fg-muted">Last success</dt>
        <dd className="text-fg">{when(provider.last_success_at)}</dd>
        <dt className="text-fg-muted">Last failure</dt>
        <dd className="text-fg">
          {when(provider.last_failure_at)}
          {provider.last_error_code ? ` (${provider.last_error_code})` : ''}
        </dd>
      </dl>
      <Button
        variant="transparent"
        border="solid"
        fullWidth={false}
        className="w-fit"
        disabled={!provider.configured || validate.isPending}
        onClick={() => validate.mutate()}
      >
        {validate.isPending ? 'Checking…' : 'Check the connection'}
      </Button>
      {validate.data && <CheckResult check={validate.data} />}
      {validate.error ? <Alert variant="error">{describeError(validate.error)}</Alert> : null}
    </div>
  );
};

export const AiProviders = () => {
  const [offset, setOffset] = useState(0);
  const providers = useQuery(adminQueries.aiProviders());
  const failures = useQuery({
    ...adminQueries.aiFailures(offset),
    placeholderData: keepPreviousData,
  });

  return (
    <div className="flex flex-col gap-8">
      <header className="flex flex-col gap-2">
        <h1 className="font-heading text-[28px] font-bold text-fg">AI providers</h1>
        <p className="max-w-[70ch] text-[15px] text-fg-muted">
          Keys live only in the server&apos;s environment. Check that a provider answers with one
          tiny request; choose models on the Settings page.
        </p>
      </header>
      <QueryState query={providers} loadingTitle="Loading providers">
        {(rows) => (
          <div className="grid gap-4 lg:grid-cols-2">
            {rows.map((provider) => (
              <Provider key={provider.key} provider={provider} />
            ))}
          </div>
        )}
      </QueryState>
      <Section title="Failed requests" plain>
        <QueryState query={failures} loadingTitle="Loading failures">
          {(page) => (
            <div className="flex flex-col gap-4">
              <AiFailures rows={page.items} />
              <Pager
                offset={page.offset}
                total={page.total}
                pageSize={LIST_PAGE_SIZE}
                onChange={setOffset}
              />
            </div>
          )}
        </QueryState>
      </Section>
    </div>
  );
};
