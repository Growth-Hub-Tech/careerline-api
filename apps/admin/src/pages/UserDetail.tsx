import { useQuery } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import {
  API_ROUTES,
  formatDate,
  formatMoney,
  type AdminUser,
  type Payment,
  type ResultSummary,
} from '@careerline/shared';
import { LINK_CLASS } from '@careerline/ui/Button';
import { QueryState } from '@careerline/ui/PageState';
import { Section } from '@careerline/ui/Section';
import { Table, type TableColumn } from '@careerline/ui/Table';
import { AccountActions, type AccountAction, type ActionCopy } from '../components/AccountActions';
import { AccountState } from '../components/AccountState';
import { adminQueries, apiDelete, apiPost } from '../lib/api';

const CONFIRM: Record<AccountAction, ActionCopy> = {
  suspend: {
    title: 'Suspend this account?',
    description: 'Their sessions end now and they cannot sign in until you lift the suspension.',
    label: 'Suspend',
  },
  unsuspend: {
    title: 'Lift the suspension?',
    description: 'They can sign in again.',
    label: 'Lift suspension',
  },
  delete: {
    title: 'Delete this account?',
    description:
      'Their personal data is erased now and the account is anonymised. Payments are kept. This cannot be undone.',
    label: 'Delete account',
  },
};

const RESULTS: readonly TableColumn<ResultSummary>[] = [
  { key: 'skill', header: 'Skill', render: (row) => row.skill_name },
  { key: 'level', header: 'Level', render: (row) => row.level },
  { key: 'score', header: 'Score', align: 'right', render: (row) => `${row.percentage_score}%` },
  { key: 'date', header: 'Finished', render: (row) => formatDate(row.completed_at) },
];

const PAYMENTS: readonly TableColumn<Payment>[] = [
  { key: 'date', header: 'Date', render: (row) => formatDate(row.created_at) },
  { key: 'what', header: 'What', render: (row) => row.description },
  { key: 'amount', header: 'Amount', align: 'right', render: (row) => formatMoney(row.amount) },
  { key: 'status', header: 'Status', render: (row) => row.status },
  { key: 'reference', header: 'Reference', render: (row) => <code>{row.reference}</code> },
];

const run = (action: AccountAction, learnerId: number) => {
  if (action === 'delete') return apiDelete<AdminUser>(API_ROUTES.admin.user(learnerId));
  const path =
    action === 'suspend'
      ? API_ROUTES.admin.suspendUser(learnerId)
      : API_ROUTES.admin.unsuspendUser(learnerId);
  return apiPost<AdminUser>(path);
};

export const UserDetail = () => {
  const learnerId = Number(useParams().learnerId);
  const user = useQuery(adminQueries.user(learnerId));

  return (
    <div className="flex flex-col gap-8">
      <Link to="/users" className={`${LINK_CLASS} w-fit`}>
        All people
      </Link>
      <QueryState query={user} loadingTitle="Loading the account">
        {(data) => (
          <>
            <header className="flex flex-col gap-2">
              <h1 className="flex flex-wrap items-center gap-3 font-heading text-[28px] font-bold text-fg">
                {data.full_name}
                <AccountState state={data.state} />
              </h1>
              <p className="text-[15px] break-all text-fg-muted">
                {data.email}
                {data.phone_number ? ` · ${data.phone_number}` : ''} · {data.account_kind}
                {data.created_at ? ` · joined ${formatDate(data.created_at)}` : ''}
              </p>
              {data.organisation && (
                <p className="text-[15px] text-fg-muted">
                  {data.organisation.role} at{' '}
                  <Link
                    to={`/organisations/${data.organisation.organisation_id}`}
                    className={LINK_CLASS}
                  >
                    {data.organisation.name}
                  </Link>
                </p>
              )}
            </header>
            <AccountActions
              state={data.state}
              copy={CONFIRM}
              run={(action) => run(action, data.learner_id)}
            />
            <Section title="Learning and credits">
              <p className="text-[15px] text-fg">
                {data.learning_paths} learning paths ({data.learning_paths_completed} completed) ·{' '}
                {data.credits} credits
              </p>
            </Section>
            <Section title="Latest results" plain>
              <Table
                caption="Latest results"
                columns={RESULTS}
                rows={data.results}
                getRowKey={(row) => String(row.result_id)}
                empty="No finished tests."
              />
            </Section>
            <Section title="Payments" plain>
              <Table
                caption="Payments"
                columns={PAYMENTS}
                rows={data.payments}
                getRowKey={(row) => row.reference}
                empty="No payments."
              />
            </Section>
          </>
        )}
      </QueryState>
    </div>
  );
};
