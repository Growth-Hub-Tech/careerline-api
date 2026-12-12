import { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import {
  API_ROUTES,
  describeError,
  formatDate,
  type AIProvider,
  type AIProviderCreate,
} from '@careerline/shared';
import { aiProviderSchema, type AiProviderValues } from '@careerline/validation';
import { Alert } from '@careerline/ui/Alert';
import { Badge } from '@careerline/ui/Badge';
import { Button } from '@careerline/ui/Button';
import { Checkbox } from '@careerline/ui/Checkbox';
import { QueryState } from '@careerline/ui/PageState';
import { Section } from '@careerline/ui/Section';
import { Select } from '@careerline/ui/Select';
import { Table, type TableColumn } from '@careerline/ui/Table';
import { TextField } from '@careerline/ui/TextField';
import { adminKeys, adminQueries, apiPatch, apiPost } from '../lib/api';
import { queryClient } from '../lib/queryClient';

const EMPTY: AiProviderValues = {
  name: '',
  kind: 'openai',
  baseUrl: '',
  apiKey: '',
  jsonSchema: false,
  streaming: false,
  embeddings: false,
};

const refresh = () =>
  Promise.all([
    queryClient.invalidateQueries({ queryKey: adminKeys.ai }),
    queryClient.invalidateQueries({ queryKey: ['admin', 'audit-log'] }),
  ]);

const statusOf = (provider: AIProvider) => {
  if (provider.status === 'verified') return <Badge status="success">Key works</Badge>;
  if (provider.status === 'failed') return <Badge status="error">Key refused</Badge>;
  return <Badge status="neutral">Not checked</Badge>;
};

const ProviderForm = ({ onDone }: { onDone: () => void }) => {
  const [values, setValues] = useState(EMPTY);
  const [problem, setProblem] = useState<string>();
  const save = useMutation({
    mutationFn: (body: AIProviderCreate) =>
      apiPost<AIProvider>(API_ROUTES.admin.ai.providers, body),
    onSuccess: () => refresh().then(onDone),
  });

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    const parsed = aiProviderSchema.safeParse(values);
    if (!parsed.success) {
      setProblem(parsed.error.issues[0]?.message);
      return;
    }
    setProblem(undefined);
    const v = parsed.data;
    save.mutate({
      name: v.name,
      kind: v.kind,
      api_key: v.apiKey,
      base_url: v.kind === 'compatible' ? v.baseUrl : null,
      capabilities: { json_schema: v.jsonSchema, streaming: v.streaming, embeddings: v.embeddings },
    });
  };

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      {problem && <Alert variant="error">{problem}</Alert>}
      {save.isError && <Alert variant="error">{describeError(save.error)}</Alert>}
      <TextField
        label="Name"
        value={values.name}
        maxLength={80}
        onChange={(event) => setValues({ ...values, name: event.target.value })}
      />
      <Select
        label="Kind"
        value={values.kind}
        options={[
          { value: 'openai', label: 'OpenAI' },
          { value: 'compatible', label: 'OpenAI-compatible service' },
        ]}
        onChange={(event) =>
          setValues({ ...values, kind: event.target.value as AiProviderValues['kind'] })
        }
      />
      {values.kind === 'compatible' && (
        <>
          <TextField
            label="Address"
            value={values.baseUrl}
            hint="The service’s https address, for example https://llm.example.com/v1"
            onChange={(event) => setValues({ ...values, baseUrl: event.target.value })}
          />
          <Checkbox
            label="Can answer to a JSON schema"
            checked={values.jsonSchema}
            onChange={(event) => setValues({ ...values, jsonSchema: event.target.checked })}
          />
          <Checkbox
            label="Can stream"
            checked={values.streaming}
            onChange={(event) => setValues({ ...values, streaming: event.target.checked })}
          />
          <Checkbox
            label="Has embeddings"
            checked={values.embeddings}
            onChange={(event) => setValues({ ...values, embeddings: event.target.checked })}
          />
        </>
      )}
      <TextField
        label="API key"
        type="password"
        autoComplete="off"
        value={values.apiKey}
        hint="Stored encrypted and never shown again. It’s checked with one tiny request when you save."
        onChange={(event) => setValues({ ...values, apiKey: event.target.value })}
      />
      <div className="flex flex-wrap gap-3">
        <Button type="submit" fullWidth={false} isLoading={save.isPending}>
          Save and check the key
        </Button>
        <Button variant="transparent" border="solid" fullWidth={false} onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
};

const KeyForm = ({ provider, onDone }: { provider: AIProvider; onDone: () => void }) => {
  const [apiKey, setApiKey] = useState('');
  const save = useMutation({
    mutationFn: () =>
      apiPatch<AIProvider>(API_ROUTES.admin.ai.provider(provider.id), { api_key: apiKey.trim() }),
    onSuccess: () => refresh().then(onDone),
  });
  return (
    <form
      noValidate
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (apiKey.trim().length >= 8) save.mutate();
      }}
    >
      {save.isError && <Alert variant="error">{describeError(save.error)}</Alert>}
      <TextField
        label={`New API key for ${provider.name}`}
        type="password"
        autoComplete="off"
        value={apiKey}
        onChange={(event) => setApiKey(event.target.value)}
      />
      <div className="flex flex-wrap gap-3">
        <Button type="submit" fullWidth={false} isLoading={save.isPending}>
          Replace and check the key
        </Button>
        <Button variant="transparent" border="solid" fullWidth={false} onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
};

export const AiProviders = () => {
  const providers = useQuery(adminQueries.aiProviders());
  const [adding, setAdding] = useState(false);
  const [rekeying, setRekeying] = useState<AIProvider>();
  const verify = useMutation({
    mutationFn: (providerId: number) =>
      apiPost<AIProvider>(API_ROUTES.admin.ai.verifyProvider(providerId), {}),
    onSettled: refresh,
  });

  const columns: readonly TableColumn<AIProvider>[] = [
    { key: 'name', header: 'Name', render: (p) => p.name },
    {
      key: 'kind',
      header: 'Kind',
      render: (p) => (p.kind === 'openai' ? 'OpenAI' : `Compatible (${p.base_url ?? ''})`),
    },
    { key: 'key', header: 'Key', render: (p) => <code>••••{p.key_last4}</code> },
    { key: 'status', header: 'Status', render: statusOf },
    {
      key: 'checked',
      header: 'Checked',
      render: (p) =>
        p.last_error ?? (p.verified_at ? formatDate(p.verified_at, { withTime: true }) : '—'),
    },
    {
      key: 'actions',
      header: '',
      align: 'right',
      render: (p) => (
        <div className="flex justify-end gap-2">
          <Button
            variant="transparent"
            border="solid"
            fullWidth={false}
            className="h-9 text-[14px]"
            aria-label={`Check the key of ${p.name}`}
            isLoading={verify.isPending && verify.variables === p.id}
            onClick={() => verify.mutate(p.id)}
          >
            Check
          </Button>
          <Button
            variant="transparent"
            border="solid"
            fullWidth={false}
            className="h-9 text-[14px]"
            aria-label={`Replace the key of ${p.name}`}
            onClick={() => setRekeying(p)}
          >
            Replace key
          </Button>
        </div>
      ),
    },
  ];

  return (
    <div className="flex max-w-[1100px] flex-col gap-8">
      <header className="flex flex-col gap-2">
        <h1 className="font-heading text-[28px] font-bold text-fg">AI providers</h1>
        <p className="max-w-[70ch] text-[15px] text-fg-muted">
          Every AI request in CareerLine goes through these. A provider answers only once its key
          works; choose the active one in AI settings. Keys are stored encrypted and never shown.
        </p>
      </header>
      {verify.isError && <Alert variant="error">{describeError(verify.error)}</Alert>}
      {rekeying && (
        <Section title={`Replace the key of ${rekeying.name}`}>
          <KeyForm provider={rekeying} onDone={() => setRekeying(undefined)} />
        </Section>
      )}
      {adding ? (
        <Section title="New provider">
          <ProviderForm onDone={() => setAdding(false)} />
        </Section>
      ) : (
        <Button fullWidth={false} className="self-start" onClick={() => setAdding(true)}>
          New provider
        </Button>
      )}
      <QueryState query={providers} loadingTitle="Loading the providers">
        {(list) => (
          <Table
            caption="AI providers"
            columns={columns}
            rows={list}
            getRowKey={(p) => String(p.id)}
            empty="No providers yet. Until one is set up, the server’s OPENAI_API_KEY is used if it has one."
          />
        )}
      </QueryState>
    </div>
  );
};
