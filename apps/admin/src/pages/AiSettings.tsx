import { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import {
  API_ROUTES,
  describeError,
  formatDate,
  type AIConfig,
  type AIConfigUpdate,
  type AIPrice,
  type AIProvider,
  type AITask,
  type AITaskUpdate,
} from '@careerline/shared';
import { aiModelSchema } from '@careerline/validation';
import { Alert } from '@careerline/ui/Alert';
import { Badge } from '@careerline/ui/Badge';
import { Button } from '@careerline/ui/Button';
import { Checkbox } from '@careerline/ui/Checkbox';
import { QueryState } from '@careerline/ui/PageState';
import { Section } from '@careerline/ui/Section';
import { Select } from '@careerline/ui/Select';
import { Table, type TableColumn } from '@careerline/ui/Table';
import { TextField } from '@careerline/ui/TextField';
import { adminKeys, adminQueries, apiPost, apiPut } from '../lib/api';
import { queryClient } from '../lib/queryClient';

const refresh = () =>
  Promise.all([
    queryClient.invalidateQueries({ queryKey: adminKeys.ai }),
    queryClient.invalidateQueries({ queryKey: ['admin', 'audit-log'] }),
  ]);

const orNull = (text: string) => text.trim() || null;

const providerOptions = (providers: readonly AIProvider[], none: string) => [
  { value: '', label: none },
  ...providers.map((p) => ({
    value: String(p.id),
    label: p.status === 'verified' ? p.name : `${p.name} (key not working)`,
    disabled: p.status !== 'verified',
  })),
];

const ConfigForm = ({
  config,
  providers,
}: {
  config: AIConfig;
  providers: readonly AIProvider[];
}) => {
  const [values, setValues] = useState({
    active: config.active_provider_id ? String(config.active_provider_id) : '',
    defaultModel: config.default_model ?? '',
    embeddingModel: config.embedding_model ?? '',
    fallback: config.fallback_provider_id ? String(config.fallback_provider_id) : '',
    fallbackModel: config.fallback_model ?? '',
  });
  const [problem, setProblem] = useState<string>();
  const save = useMutation({
    mutationFn: (body: AIConfigUpdate) => apiPut<AIConfig>(API_ROUTES.admin.ai.config, body),
    onSuccess: refresh,
  });

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    const models = [values.defaultModel, values.embeddingModel, values.fallbackModel];
    const bad = models.map((m) => aiModelSchema.safeParse(m)).find((r) => !r.success);
    if (bad && !bad.success) {
      setProblem(bad.error.issues[0]?.message);
      return;
    }
    setProblem(undefined);
    save.mutate({
      active_provider_id: values.active ? Number(values.active) : null,
      default_model: orNull(values.defaultModel),
      embedding_model: orNull(values.embeddingModel),
      fallback_provider_id: values.fallback ? Number(values.fallback) : null,
      fallback_model: orNull(values.fallbackModel),
    });
  };

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      {!config.secrets_key_set && (
        <Alert variant="warning">
          AI_SECRETS_KEY isn’t set on the server, so provider keys can’t be saved.
        </Alert>
      )}
      {problem && <Alert variant="error">{problem}</Alert>}
      {save.isError && <Alert variant="error">{describeError(save.error)}</Alert>}
      {save.isSuccess && <Alert variant="success">Saved. New AI requests use these now.</Alert>}
      <Select
        label="Active provider"
        value={values.active}
        options={providerOptions(
          providers,
          config.environment_key_set ? 'The server’s OPENAI_API_KEY' : 'None (AI is off)',
        )}
        onChange={(event) => setValues({ ...values, active: event.target.value })}
      />
      <TextField
        label="Default model"
        value={values.defaultModel}
        placeholder="gpt-4o-mini"
        hint="Used by every task that has no model of its own"
        onChange={(event) => setValues({ ...values, defaultModel: event.target.value })}
      />
      <TextField
        label="Embedding model"
        value={values.embeddingModel}
        placeholder="text-embedding-3-small"
        onChange={(event) => setValues({ ...values, embeddingModel: event.target.value })}
      />
      <Select
        label="Fallback provider"
        value={values.fallback}
        options={providerOptions(providers, 'None')}
        hint="Tried when the active provider keeps failing"
        onChange={(event) => setValues({ ...values, fallback: event.target.value })}
      />
      <TextField
        label="Fallback model"
        value={values.fallbackModel}
        hint="On the fallback provider, or on the active one when there is no fallback provider"
        onChange={(event) => setValues({ ...values, fallbackModel: event.target.value })}
      />
      <Button type="submit" fullWidth={false} className="self-start" isLoading={save.isPending}>
        Save settings
      </Button>
    </form>
  );
};

const TaskForm = ({
  task,
  providers,
  onDone,
}: {
  task: AITask;
  providers: readonly AIProvider[];
  onDone: () => void;
}) => {
  const [values, setValues] = useState({
    provider: task.provider_id ? String(task.provider_id) : '',
    model: task.model ?? '',
    temperature: task.temperature ?? '',
    maxTokens: task.max_output_tokens ? String(task.max_output_tokens) : '',
    enabled: task.enabled,
  });
  const [problem, setProblem] = useState<string>();
  const save = useMutation({
    mutationFn: (body: AITaskUpdate) =>
      apiPut<AITask>(API_ROUTES.admin.ai.task(task.task_key), body),
    onSuccess: () => refresh().then(onDone),
  });

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    const temperature = String(values.temperature).trim();
    if (!aiModelSchema.safeParse(values.model).success) {
      setProblem('Use a model name like gpt-4o-mini');
      return;
    }
    if (temperature && !/^(0(\.\d{1,2})?|1(\.\d{1,2})?|2(\.0{1,2})?)$/.test(temperature)) {
      setProblem('Temperature is between 0 and 2, like 0.3');
      return;
    }
    if (values.maxTokens && !/^[1-9]\d{1,4}$/.test(values.maxTokens)) {
      setProblem('Maximum output is a whole number of tokens, from 16 to 32000');
      return;
    }
    setProblem(undefined);
    save.mutate({
      provider_id: values.provider ? Number(values.provider) : null,
      model: orNull(values.model),
      temperature: temperature || null,
      max_output_tokens: values.maxTokens ? Number(values.maxTokens) : null,
      enabled: values.enabled,
    });
  };

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      {problem && <Alert variant="error">{problem}</Alert>}
      {save.isError && <Alert variant="error">{describeError(save.error)}</Alert>}
      <Select
        label="Provider"
        value={values.provider}
        options={providerOptions(providers, 'The active provider')}
        onChange={(event) => setValues({ ...values, provider: event.target.value })}
      />
      <TextField
        label="Model"
        value={values.model}
        hint="Empty: the default model"
        onChange={(event) => setValues({ ...values, model: event.target.value })}
      />
      <TextField
        label="Temperature"
        value={String(values.temperature)}
        hint="Empty: the task’s own. Some models ignore it."
        onChange={(event) => setValues({ ...values, temperature: event.target.value })}
      />
      <TextField
        label="Maximum output tokens"
        value={values.maxTokens}
        hint="Empty: the task’s own"
        onChange={(event) => setValues({ ...values, maxTokens: event.target.value })}
      />
      <Checkbox
        label="On"
        checked={values.enabled}
        onChange={(event) => setValues({ ...values, enabled: event.target.checked })}
      />
      <div className="flex flex-wrap gap-3">
        <Button type="submit" fullWidth={false} isLoading={save.isPending}>
          Save task
        </Button>
        <Button variant="transparent" border="solid" fullWidth={false} onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
};

const PriceForm = () => {
  const [values, setValues] = useState({ model: '', input: '', output: '' });
  const [problem, setProblem] = useState<string>();
  const save = useMutation({
    mutationFn: () =>
      apiPost<AIPrice>(API_ROUTES.admin.ai.prices, {
        model: values.model.trim(),
        input_per_mtok: values.input.trim(),
        output_per_mtok: values.output.trim(),
      }),
    onSuccess: () => refresh().then(() => setValues({ model: '', input: '', output: '' })),
  });
  const money = /^\d+(\.\d{1,6})?$/;
  return (
    <form
      noValidate
      className="flex flex-col gap-4"
      onSubmit={(event) => {
        event.preventDefault();
        if (!values.model.trim() || !aiModelSchema.safeParse(values.model).success) {
          setProblem('Name the model, like gpt-4o-mini');
        } else if (!money.test(values.input.trim()) || !money.test(values.output.trim())) {
          setProblem('Enter dollars per million tokens, like 0.15');
        } else {
          setProblem(undefined);
          save.mutate();
        }
      }}
    >
      {problem && <Alert variant="error">{problem}</Alert>}
      {save.isError && <Alert variant="error">{describeError(save.error)}</Alert>}
      <div className="grid gap-4 sm:grid-cols-3">
        <TextField
          label="Model"
          value={values.model}
          onChange={(event) => setValues({ ...values, model: event.target.value })}
        />
        <TextField
          label="Input, $ per million tokens"
          value={values.input}
          onChange={(event) => setValues({ ...values, input: event.target.value })}
        />
        <TextField
          label="Output, $ per million tokens"
          value={values.output}
          onChange={(event) => setValues({ ...values, output: event.target.value })}
        />
      </div>
      <Button type="submit" fullWidth={false} className="self-start" isLoading={save.isPending}>
        Add price
      </Button>
    </form>
  );
};

export const AiSettings = () => {
  const config = useQuery(adminQueries.aiConfig());
  const providers = useQuery(adminQueries.aiProviders());
  const tasks = useQuery(adminQueries.aiTasks());
  const prices = useQuery(adminQueries.aiPrices());
  const [editing, setEditing] = useState<AITask>();
  const providerList = providers.data ?? [];

  const taskColumns: readonly TableColumn<AITask>[] = [
    {
      key: 'task',
      header: 'Task',
      render: (t) => (
        <span>
          <code className="text-[13px]">{t.task_key}</code>{' '}
          <span className="text-fg-muted">{t.prompt_version}</span>
        </span>
      ),
    },
    {
      key: 'now',
      header: 'Answered by',
      render: (t) =>
        t.effective_model ? `${t.effective_provider} · ${t.effective_model}` : 'Nobody',
    },
    {
      key: 'state',
      header: 'State',
      render: (t) =>
        t.enabled ? <Badge status="success">On</Badge> : <Badge status="neutral">Off</Badge>,
    },
    {
      key: 'edit',
      header: '',
      align: 'right',
      render: (t) => (
        <Button
          variant="transparent"
          border="solid"
          fullWidth={false}
          className="h-9 text-[14px]"
          aria-label={`Change ${t.task_key}`}
          onClick={() => setEditing(t)}
        >
          Change
        </Button>
      ),
    },
  ];

  const priceColumns: readonly TableColumn<AIPrice>[] = [
    { key: 'model', header: 'Model', render: (p) => <code>{p.model}</code> },
    {
      key: 'who',
      header: 'For',
      render: (p) =>
        p.provider_id
          ? (providerList.find((x) => x.id === p.provider_id)?.name ?? `Provider ${p.provider_id}`)
          : 'Every OpenAI provider',
    },
    { key: 'input', header: 'Input $/M', align: 'right', render: (p) => p.input_per_mtok },
    { key: 'output', header: 'Output $/M', align: 'right', render: (p) => p.output_per_mtok },
    { key: 'from', header: 'From', render: (p) => formatDate(p.effective_from) },
  ];

  return (
    <div className="flex max-w-[1100px] flex-col gap-8">
      <header className="flex flex-col gap-2">
        <h1 className="font-heading text-[28px] font-bold text-fg">AI settings</h1>
        <p className="max-w-[70ch] text-[15px] text-fg-muted">
          Which provider and model answer each AI task. Changes apply to the next request and are in
          the audit log. The prices are CareerLine’s own records, used to estimate costs.
        </p>
      </header>
      <Section title="Platform">
        <QueryState query={config} loadingTitle="Loading the settings">
          {(data) => <ConfigForm config={data} providers={providerList} />}
        </QueryState>
      </Section>
      {editing && (
        <Section title={`Change ${editing.task_key}`}>
          <TaskForm task={editing} providers={providerList} onDone={() => setEditing(undefined)} />
        </Section>
      )}
      <Section title="Tasks">
        <QueryState query={tasks} loadingTitle="Loading the tasks">
          {(list) => (
            <Table
              caption="AI tasks"
              columns={taskColumns}
              rows={list}
              getRowKey={(t) => t.task_key}
              empty="No tasks."
            />
          )}
        </QueryState>
      </Section>
      <Section title="Prices">
        <PriceForm />
        <QueryState query={prices} loadingTitle="Loading the prices">
          {(list) => (
            <Table
              caption="Model prices"
              columns={priceColumns}
              rows={list}
              getRowKey={(p) => String(p.id)}
              empty="No prices: costs show as unpriced."
            />
          )}
        </QueryState>
      </Section>
    </div>
  );
};
