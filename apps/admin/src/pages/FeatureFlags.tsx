import { useState } from 'react';
import { useMutation, useQuery } from '@tanstack/react-query';
import {
  API_ROUTES,
  describeError,
  formatDate,
  type AdminFeatureFlag,
  type AdminFeatureFlagUpdate,
} from '@careerline/shared';
import { Alert } from '@careerline/ui/Alert';
import { Badge } from '@careerline/ui/Badge';
import { Button } from '@careerline/ui/Button';
import { Checkbox } from '@careerline/ui/Checkbox';
import { QueryState } from '@careerline/ui/PageState';
import { Section } from '@careerline/ui/Section';
import { Table, type TableColumn } from '@careerline/ui/Table';
import { TextField } from '@careerline/ui/TextField';
import { adminKeys, adminQueries, apiPut } from '../lib/api';
import { queryClient } from '../lib/queryClient';

const KEY_PATTERN = /^[a-z0-9][a-z0-9_.-]{0,79}$/;

interface Draft {
  readonly key: string;
  readonly description: string;
  readonly enabled: boolean;
  readonly organisations: string;
}

const EMPTY: Draft = { key: '', description: '', enabled: false, organisations: '' };

const draftOf = (flag: AdminFeatureFlag): Draft => ({
  key: flag.key,
  description: flag.description ?? '',
  enabled: flag.enabled,
  organisations: flag.organisation_ids.join(', '),
});

// "12, 40" -> [12, 40]; undefined when something isn't a whole number
const parseIds = (text: string): number[] | undefined => {
  const parts = text
    .split(/[\s,]+/)
    .map((part) => part.trim())
    .filter(Boolean);
  if (!parts.every((part) => /^[1-9]\d*$/.test(part))) return undefined;
  return parts.map(Number);
};

const stateOf = (flag: AdminFeatureFlag) => {
  if (flag.enabled) return <Badge status="success">On for everyone</Badge>;
  const count = flag.organisation_ids.length;
  if (count > 0) {
    return (
      <Badge status="info">
        On for {count} organisation{count === 1 ? '' : 's'}
      </Badge>
    );
  }
  return <Badge status="neutral">Off</Badge>;
};

const FlagForm = ({ draft, onDone }: { draft: Draft; onDone: () => void }) => {
  const [values, setValues] = useState(draft);
  const [problem, setProblem] = useState<string>();
  const isNew = draft.key === '';
  const save = useMutation({
    mutationFn: ({ key, body }: { key: string; body: AdminFeatureFlagUpdate }) =>
      apiPut<AdminFeatureFlag>(API_ROUTES.admin.featureFlag(key), body),
    onSuccess: () =>
      Promise.all([
        queryClient.invalidateQueries({ queryKey: adminKeys.featureFlags }),
        queryClient.invalidateQueries({ queryKey: ['admin', 'audit-log'] }),
      ]).then(onDone),
  });

  const submit = (event: React.FormEvent) => {
    event.preventDefault();
    const key = values.key.trim();
    const ids = parseIds(values.organisations);
    if (!KEY_PATTERN.test(key)) {
      setProblem('Use lower-case letters, digits, dots, dashes or underscores for the key.');
      return;
    }
    if (ids === undefined) {
      setProblem('List organisation ids as numbers separated by commas.');
      return;
    }
    setProblem(undefined);
    save.mutate({
      key,
      body: {
        enabled: values.enabled,
        organisation_ids: ids,
        description: values.description.trim() || null,
      },
    });
  };

  return (
    <form onSubmit={submit} noValidate className="flex flex-col gap-4">
      {problem && <Alert variant="error">{problem}</Alert>}
      {save.isError && <Alert variant="error">{describeError(save.error)}</Alert>}
      <TextField
        label="Key"
        value={values.key}
        readOnly={!isNew}
        hint={isNew ? 'For example assessment_builder. It can’t be changed later.' : undefined}
        onChange={(event) => setValues({ ...values, key: event.target.value })}
      />
      <TextField
        label="Description (optional)"
        value={values.description}
        maxLength={300}
        onChange={(event) => setValues({ ...values, description: event.target.value })}
      />
      <Checkbox
        label="On for everyone"
        checked={values.enabled}
        onChange={(event) => setValues({ ...values, enabled: event.target.checked })}
      />
      <TextField
        label="Also on for these organisations (ids)"
        value={values.organisations}
        hint="While it’s off for everyone, it’s still on for these. For example: 12, 40"
        onChange={(event) => setValues({ ...values, organisations: event.target.value })}
      />
      <div className="flex flex-wrap gap-3">
        <Button type="submit" fullWidth={false} isLoading={save.isPending}>
          Save flag
        </Button>
        <Button variant="transparent" border="solid" fullWidth={false} onClick={onDone}>
          Cancel
        </Button>
      </div>
    </form>
  );
};

export const FeatureFlags = () => {
  const flags = useQuery(adminQueries.featureFlags());
  const [editing, setEditing] = useState<Draft>();

  const columns: readonly TableColumn<AdminFeatureFlag>[] = [
    {
      key: 'key',
      header: 'Key',
      render: (flag) => <code className="text-[13px]">{flag.key}</code>,
    },
    { key: 'description', header: 'Description', render: (flag) => flag.description ?? '' },
    { key: 'state', header: 'State', render: stateOf },
    {
      key: 'organisations',
      header: 'Organisations',
      render: (flag) => flag.organisation_ids.join(', ') || '—',
    },
    {
      key: 'updated',
      header: 'Changed',
      render: (flag) => formatDate(flag.updated_at, { withTime: true }),
    },
    {
      key: 'edit',
      header: '',
      align: 'right',
      render: (flag) => (
        <Button
          variant="transparent"
          border="solid"
          fullWidth={false}
          className="h-9 text-[14px]"
          aria-label={`Change ${flag.key}`}
          onClick={() => setEditing(draftOf(flag))}
        >
          Change
        </Button>
      ),
    },
  ];

  return (
    <div className="flex max-w-[1100px] flex-col gap-8">
      <header className="flex flex-col gap-2">
        <h1 className="font-heading text-[28px] font-bold text-fg">Feature flags</h1>
        <p className="max-w-[70ch] text-[15px] text-fg-muted">
          Large features ship turned off. Turn one on for a test organisation first, then for
          everyone. The server checks the same flags, and every change is in the audit log.
        </p>
      </header>
      {editing ? (
        <Section title={editing.key ? `Change ${editing.key}` : 'New flag'}>
          <FlagForm draft={editing} onDone={() => setEditing(undefined)} />
        </Section>
      ) : (
        <Button fullWidth={false} className="self-start" onClick={() => setEditing(EMPTY)}>
          New flag
        </Button>
      )}
      <QueryState query={flags} loadingTitle="Loading the flags">
        {(list) => (
          <Table
            caption="Feature flags"
            columns={columns}
            rows={list}
            getRowKey={(flag) => flag.key}
            empty="No flags yet. A feature with no flag is off."
          />
        )}
      </QueryState>
    </div>
  );
};
