import { useState } from 'react';
import { keepPreviousData, useQuery } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { formatDate, type AdminOrganisation } from '@careerline/shared';
import { LINK_CLASS } from '@careerline/ui/Button';
import { QueryState } from '@careerline/ui/PageState';
import { Table, type TableColumn } from '@careerline/ui/Table';
import { AccountState } from '../components/AccountState';
import { Pager } from '../components/Pager';
import { SearchForm } from '../components/SearchForm';
import { LIST_PAGE_SIZE, adminQueries, type ListFilters } from '../lib/api';

const COLUMNS: readonly TableColumn<AdminOrganisation>[] = [
  {
    key: 'name',
    header: 'Name',
    render: (org) => (
      <Link to={`/organisations/${org.organisation_id}`} className={LINK_CLASS}>
        {org.name}
      </Link>
    ),
  },
  { key: 'members', header: 'Accounts', align: 'right', render: (org) => org.members },
  { key: 'state', header: 'State', render: (org) => <AccountState state={org.state} /> },
  { key: 'created', header: 'Created', render: (org) => formatDate(org.created_at) },
];

export const Organisations = () => {
  const [filters, setFilters] = useState<ListFilters>({ offset: 0 });
  const page = useQuery({
    ...adminQueries.organisations(filters),
    placeholderData: keepPreviousData,
  });

  return (
    <div className="flex flex-col gap-8">
      <header className="flex flex-col gap-2">
        <h1 className="font-heading text-[28px] font-bold text-fg">Organisations</h1>
        <p className="max-w-[70ch] text-[15px] text-fg-muted">
          Every organisation, newest first. Open one to see its accounts, assessments, invitations
          and credits, or to suspend or delete it.
        </p>
      </header>
      <SearchForm
        label="Name"
        placeholder="For example Acme"
        onSearch={(q) => setFilters({ offset: 0, q })}
      />
      <QueryState query={page} loadingTitle="Loading organisations">
        {({ items, total, offset }) => (
          <div className="flex flex-col gap-4">
            <Table
              caption="Organisations"
              columns={COLUMNS}
              rows={items}
              getRowKey={(org) => String(org.organisation_id)}
              empty="No organisation matches."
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
