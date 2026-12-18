import { useState } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { formatDate, type AdminUser } from '@careerline/shared';
import { LINK_CLASS } from '@careerline/ui/Button';
import { QueryState } from '@careerline/ui/PageState';
import { Table, type TableColumn } from '@careerline/ui/Table';
import { AccountState } from '../components/AccountState';
import { Pager } from '../components/Pager';
import { SearchForm } from '../components/SearchForm';
import { LIST_PAGE_SIZE, adminQueries, type ListFilters } from '../lib/api';

const COLUMNS: readonly TableColumn<AdminUser>[] = [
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
  { key: 'kind', header: 'Account', render: (user) => user.account_kind },
  { key: 'state', header: 'State', render: (user) => <AccountState state={user.state} /> },
  {
    key: 'joined',
    header: 'Joined',
    render: (user) => (user.created_at ? formatDate(user.created_at) : '—'),
  },
];

export const Users = () => {
  const [filters, setFilters] = useState<ListFilters>({ offset: 0 });
  const page = useQuery({ ...adminQueries.users(filters), placeholderData: keepPreviousData });

  return (
    <div className="flex flex-col gap-8">
      <header className="flex flex-col gap-2">
        <h1 className="font-heading text-[28px] font-bold text-fg">People</h1>
        <p className="max-w-[70ch] text-[15px] text-fg-muted">
          Every account, newest first. Open one to see its results, payments and credits, or to
          suspend or delete it.
        </p>
      </header>
      <SearchForm
        label="Name or email"
        placeholder="For example ada@"
        onSearch={(q) => setFilters({ offset: 0, q })}
      />
      <QueryState query={page} loadingTitle="Loading people">
        {({ items, total, offset }) => (
          <div className="flex flex-col gap-4">
            <Table
              caption="People"
              columns={COLUMNS}
              rows={items}
              getRowKey={(user) => String(user.learner_id)}
              empty="Nobody matches."
            />
            <Pager
              offset={offset}
              total={total}
              pageSize={LIST_PAGE_SIZE}
              onChange={(next) => setFilters({ ...filters, offset: next })}
            />
          </div>
        )}
      </QueryState>
    </div>
  );
};
