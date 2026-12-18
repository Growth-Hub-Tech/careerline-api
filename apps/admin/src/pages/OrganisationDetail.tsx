import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import {
  API_ROUTES,
  formatDate,
  type AdminOrganisation,
  type AdminOrganisationDetail,
  type OrganisationDeletion,
} from '@careerline/shared';
import { Alert } from '@careerline/ui/Alert';
import { LINK_CLASS } from '@careerline/ui/Button';
import { QueryState } from '@careerline/ui/PageState';
import { Section } from '@careerline/ui/Section';
import { Stat } from '@careerline/ui/Stat';
import { Table, type TableColumn } from '@careerline/ui/Table';
import { AccountActions, type AccountAction, type ActionCopy } from '../components/AccountActions';
import { AccountState } from '../components/AccountState';
import { adminQueries, apiDelete, apiPost } from '../lib/api';

type OrganisationUser = AdminOrganisationDetail['users'][number];

const CONFIRM: Record<AccountAction, ActionCopy> = {
  suspend: {
    title: 'Suspend this organisation?',
    description:
      'Its accounts can still sign in, but nobody can use the organisation until you lift the suspension.',
    label: 'Suspend',
  },
  unsuspend: {
    title: 'Lift the suspension?',
    description: 'Its accounts can use the organisation again.',
    label: 'Lift suspension',
  },
  delete: {
    title: 'Delete this organisation?',
    description:
      'Its accounts become individual accounts, unaccepted invitations are withdrawn and their credits returned, assessments close, shared result links stop working, its plan ends and its details are anonymised. Candidates keep their results and payments are kept. This cannot be undone.',
    label: 'Delete organisation',
  },
};

const USERS: readonly TableColumn<OrganisationUser>[] = [
  {
    key: 'name',
    header: 'Name',
    render: (user) => (
      <Link to={`/users/${user.learner_id}`} className={LINK_CLASS}>
        {user.full_name}
      </Link>
    ),
  },
  { key: 'email', header: 'Email', render: (user) => user.email },
  { key: 'role', header: 'Role', render: (user) => user.role },
  { key: 'added', header: 'Added', render: (user) => formatDate(user.added_at) },
];

const run = (
  action: AccountAction,
  organisationId: number,
): Promise<AdminOrganisation | OrganisationDeletion> => {
  if (action === 'delete') {
    return apiDelete<OrganisationDeletion>(API_ROUTES.admin.organisation(organisationId));
  }
  const path =
    action === 'suspend'
      ? API_ROUTES.admin.suspendOrganisation(organisationId)
      : API_ROUTES.admin.unsuspendOrganisation(organisationId);
  return apiPost<AdminOrganisation>(path);
};

const Deleted = ({ result }: { result: OrganisationDeletion }) => (
  <Alert variant="success" title="Organisation deleted">
    {result.memberships_ended} accounts became individual, {result.invitations_revoked} invitations
    were withdrawn ({result.invitation_credits_returned} credits returned),{' '}
    {result.versions_retired} assessment versions closed, {result.result_links_revoked} shared
    result links stopped working
    {result.plan_cancelled ? ' and its plan ended.' : '.'}
  </Alert>
);

export const OrganisationDetail = () => {
  const organisationId = Number(useParams().organisationId);
  const organisation = useQuery(adminQueries.organisation(organisationId));
  const [deletion, setDeletion] = useState<OrganisationDeletion | null>(null);

  return (
    <div className="flex flex-col gap-8">
      <Link to="/organisations" className={`${LINK_CLASS} w-fit`}>
        All organisations
      </Link>
      {deletion && <Deleted result={deletion} />}
      <QueryState query={organisation} loadingTitle="Loading the organisation">
        {(data) => (
          <>
            <header className="flex flex-col gap-2">
              <h1 className="flex flex-wrap items-center gap-3 font-heading text-[28px] font-bold text-fg">
                {data.name}
                <AccountState state={data.state} />
              </h1>
              <p className="text-[15px] break-all text-fg-muted">
                {[data.industry, data.size, data.country, data.website, data.contact_email]
                  .filter(Boolean)
                  .join(' · ')}
                {` · created ${formatDate(data.created_at)}`}
              </p>
            </header>
            <AccountActions
              state={data.state}
              copy={CONFIRM}
              run={(action) => run(action, data.organisation_id)}
              onDone={(result) => {
                if ('memberships_ended' in result) setDeletion(result);
              }}
            />
            <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
              <Stat label="Candidates" value={String(data.candidates)} />
              <Stat label="Assessments" value={String(data.assessments)} />
              <Stat
                label="Results"
                value={String(data.attempts_submitted)}
                hint="Finished attempts"
              />
              <Stat
                label="Invitations"
                value={String(data.invitations.sent)}
                hint={`${data.invitations.accepted} accepted, ${data.invitations.completed} completed, ${data.invitations.revoked} withdrawn`}
              />
              <Stat label="Assessment credits" value={String(data.credits.assessment)} />
              <Stat label="AI credits" value={String(data.credits.ai)} />
              <Stat
                label="Plan"
                value={data.plan ? data.plan.plan_name : 'None'}
                hint={
                  data.plan
                    ? `${data.plan.status}, until ${formatDate(data.plan.current_period_end)}`
                    : undefined
                }
              />
            </div>
            <Section title="Accounts" plain>
              <Table
                caption="Accounts"
                columns={USERS}
                rows={data.users}
                getRowKey={(user) => String(user.learner_id)}
                empty="No accounts."
              />
            </Section>
          </>
        )}
      </QueryState>
    </div>
  );
};
