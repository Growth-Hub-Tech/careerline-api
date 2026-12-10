import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Alert } from '@careerline/ui/Alert';
import { Button } from '@careerline/ui/Button';
import { ConfirmDialog } from '@careerline/ui/Dialog';
import { Section } from '@careerline/ui/Section';
import { QueryState } from '@careerline/ui/PageState';
import { Select } from '@careerline/ui/Select';
import { Table, type TableColumn } from '@careerline/ui/Table';
import { TextField } from '@careerline/ui/TextField';
import type { OrganisationRole, OrganisationUser } from '../../../lib/api';
import { hasStatus } from '@careerline/shared';
import { describeError } from '@careerline/shared';
import { useAccount } from '../../../lib/api/queries';
import {
  organisationQueries,
  useAddOrganisationUser,
  useChangeOrganisationRole,
  useRemoveOrganisationUser,
} from '../api/organisation';
import { formatDate } from '@careerline/shared';
import { accountCan } from '../../../lib/user';

const ROLES: readonly { value: OrganisationRole; label: string; article: string }[] = [
  { value: 'owner', label: 'Owner', article: 'an owner' },
  { value: 'admin', label: 'Admin', article: 'an admin' },
  { value: 'recruiter', label: 'Recruiter', article: 'a recruiter' },
  { value: 'viewer', label: 'Viewer (read only)', article: 'a viewer' },
];

const roleLabel = (role: OrganisationRole) => ROLES.find((item) => item.value === role)?.label;
const roleArticle = (role: OrganisationRole) =>
  ROLES.find((item) => item.value === role)?.article ?? role;

const describeAddError = (error: unknown) =>
  hasStatus(error, 404)
    ? 'There is no account with that email. Ask them to sign up first, then add them.'
    : describeError(error);

interface PeopleProps {
  readonly users: readonly OrganisationUser[];
  readonly canManage: boolean;
}

const People = ({ users, canManage }: PeopleProps) => {
  const addUser = useAddOrganisationUser();
  const changeRole = useChangeOrganisationRole();
  const removeUser = useRemoveOrganisationUser();
  const [email, setEmail] = useState('');
  const [role, setRole] = useState<OrganisationRole>('recruiter');
  const [removing, setRemoving] = useState<OrganisationUser | null>(null);
  const [changing, setChanging] = useState<{ person: OrganisationUser; role: OrganisationRole }>();
  const [notice, setNotice] = useState<string>();
  const [error, setError] = useState<string>();

  const start = () => {
    setError(undefined);
    setNotice(undefined);
  };

  const add = () => {
    start();
    addUser.mutate(
      { email: email.trim(), role },
      {
        onSuccess: (added) => {
          setNotice(`${added.full_name} can now sign in to this organisation.`);
          setEmail('');
        },
        onError: (addError) => setError(describeAddError(addError)),
      },
    );
  };

  const change = () => {
    if (!changing) return;
    const { person, role: next } = changing;
    start();
    changeRole.mutate(
      { learnerId: person.learner_id, role: next },
      {
        onSuccess: () => setNotice(`${person.full_name} is now ${roleArticle(next)}.`),
        onError: (changeError) => setError(describeError(changeError)),
        onSettled: () => setChanging(undefined),
      },
    );
  };

  const remove = () => {
    if (!removing) return;
    start();
    removeUser.mutate(removing.learner_id, {
      onSuccess: () => setNotice(`${removing.full_name} no longer has access.`),
      onError: (removeError) => setError(describeError(removeError)),
      onSettled: () => setRemoving(null),
    });
  };

  const columns: TableColumn<OrganisationUser>[] = [
    {
      key: 'name',
      header: 'Name',
      render: (row) => (
        <span className="flex flex-col">
          <span className="font-medium">{row.full_name}</span>
          <span className="text-[13px] text-slate-500">{row.email}</span>
        </span>
      ),
    },
    {
      key: 'role',
      header: 'Role',
      render: (row) =>
        canManage ? (
          <>
            <label className="sr-only" htmlFor={`role-${row.learner_id}`}>
              Role for {row.full_name}
            </label>
            <select
              id={`role-${row.learner_id}`}
              value={row.role}
              disabled={changeRole.isPending}
              onChange={(event) =>
                setChanging({ person: row, role: event.target.value as OrganisationRole })
              }
              className="focus-ring h-10 rounded-lg border border-slate-200 bg-white px-2 disabled:opacity-60"
            >
              {ROLES.map((option) => (
                <option key={option.value} value={option.value}>
                  {option.label}
                </option>
              ))}
            </select>
          </>
        ) : (
          roleLabel(row.role)
        ),
    },
    { key: 'added', header: 'Added', render: (row) => formatDate(row.added_at) },
  ];

  if (canManage) {
    columns.push({
      key: 'remove',
      header: 'Remove',
      render: (row) => (
        <button
          type="button"
          aria-label={`Remove ${row.full_name}`}
          onClick={() => setRemoving(row)}
          className="focus-ring rounded font-medium text-red-700 underline hover:text-red-900"
        >
          Remove
        </button>
      ),
    });
  }

  return (
    <div className="flex flex-col gap-6">
      {error && <Alert variant="error">{error}</Alert>}
      {notice && <Alert variant="success">{notice}</Alert>}

      {canManage ? (
        <Section title="Add a person">
          <p className="text-[14px] text-slate-600">
            They need a CareerLine AI account first. Owners and admins can change users; recruiters
            can send tests.
          </p>
          <div className="grid gap-4 sm:grid-cols-[1fr_200px]">
            <TextField
              label="Email"
              type="email"
              value={email}
              onChange={(event) => setEmail(event.target.value)}
            />
            <Select
              label="Role"
              options={ROLES}
              value={role}
              onChange={(event) => setRole(event.target.value as OrganisationRole)}
            />
          </div>
          <Button
            fullWidth={false}
            className="self-start"
            disabled={!/^[^\s@]+@[^\s@]+\.[^\s@]+$/.test(email.trim())}
            isLoading={addUser.isPending}
            onClick={add}
          >
            Add person
          </Button>
        </Section>
      ) : (
        <p className="text-[15px] text-slate-600">
          Only owners and admins can change who has access.
        </p>
      )}

      <Table
        caption="People with access"
        columns={columns}
        rows={users}
        getRowKey={(row) => String(row.learner_id)}
      />

      <ConfirmDialog
        open={removing !== null}
        title={`Remove ${removing?.full_name ?? ''}?`}
        description="Their own account stays. They lose access to this organisation."
        confirmLabel="Remove"
        isPending={removeUser.isPending}
        onConfirm={remove}
        onClose={() => setRemoving(null)}
      />

      <ConfirmDialog
        open={changing !== undefined}
        title={`Make ${changing?.person.full_name ?? ''} ${changing ? roleArticle(changing.role) : ''}?`}
        description={
          changing?.role === 'owner'
            ? 'Owners can manage everyone, including other owners.'
            : 'They keep their account. What they can do in this organisation changes now.'
        }
        confirmLabel="Change role"
        isPending={changeRole.isPending}
        onConfirm={change}
        onClose={() => setChanging(undefined)}
      />
    </div>
  );
};

const OrganisationPeople = ({ canManage }: { canManage: boolean }) => {
  const users = useQuery(organisationQueries.users());

  return (
    <QueryState query={users} loadingTitle="Loading the people">
      {(list) => <People users={list} canManage={canManage} />}
    </QueryState>
  );
};

export const Users = () => {
  const account = useAccount();

  return (
    <div className="flex w-full max-w-[1000px] flex-col gap-8 px-5 py-10 sm:px-20">
      <header className="flex flex-col gap-2">
        <h1 className="page-title">Users</h1>
        <p className="text-[15px] text-slate-600">People who can sign in to your organisation.</p>
      </header>
      <QueryState query={account} loadingTitle="Loading the people">
        {(me) =>
          me.organisation_id == null ? (
            <p className="text-[15px] text-slate-600">
              Your account is not part of an organisation yet.
            </p>
          ) : (
            <OrganisationPeople canManage={accountCan(me, 'organisation.users.manage')} />
          )
        }
      </QueryState>
    </div>
  );
};
