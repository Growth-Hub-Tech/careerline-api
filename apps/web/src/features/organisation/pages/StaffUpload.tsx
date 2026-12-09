import { useId, useState, type DragEvent } from 'react';
import { useQueries } from '@tanstack/react-query';
import { Link } from 'react-router-dom';
import { Alert } from '@careerline/ui/Alert';
import { Button, SECONDARY_ACTION } from '@careerline/ui/Button';
import { QueryState } from '@careerline/ui/PageState';
import { Table, type TableColumn } from '@careerline/ui/Table';
import type { RoleSummary, TeamMemberCreate } from '../../../lib/api';
import { describeError } from '@careerline/shared';
import { combineResults, roleQueries } from '../../../lib/api/queries';
import { organisationQueries, useUploadRoster } from '../api/organisation';
import {
  readStaffList,
  STAFF_LIST_TEMPLATE,
  type StaffList,
  type StaffRow,
} from '../lib/staffList';

const TEMPLATE_HREF = `data:text/csv;charset=utf-8,${encodeURIComponent(STAFF_LIST_TEMPLATE)}`;

const COLUMNS: readonly TableColumn<StaffRow>[] = [
  { key: 'line', header: 'Row', render: (row) => row.line },
  { key: 'name', header: 'Name', render: (row) => row.values[0] },
  { key: 'email', header: 'Email', render: (row) => row.values[1] },
  { key: 'department', header: 'Department', render: (row) => row.values[2] },
  { key: 'role', header: 'Role', render: (row) => row.values[3] },
  {
    key: 'problems',
    header: 'Problems',
    render: (row) =>
      row.errors.length === 0 ? (
        <span className="text-teal-700">Ready</span>
      ) : (
        <ul className="flex flex-col gap-1 text-red-700">
          {row.errors.map((error) => (
            <li key={error}>{error}</li>
          ))}
        </ul>
      ),
  },
];

const people = (count: number) => `${count} ${count === 1 ? 'person' : 'people'}`;

const Uploader = ({ roles }: { roles: readonly RoleSummary[] }) => {
  const uploadRoster = useUploadRoster();
  const [list, setList] = useState<StaffList>();

  const members = (list?.rows ?? [])
    .map((row) => row.member)
    .filter((item): item is TeamMemberCreate => item !== null);
  const broken = (list?.rows ?? []).filter((row) => row.errors.length > 0).length;

  const inputId = useId();
  const [fileName, setFileName] = useState<string>();
  const [isOver, setIsOver] = useState(false);

  const read = async (file: File | undefined) => {
    uploadRoster.reset();
    if (!file) return;
    setFileName(file.name);
    setList(readStaffList(await file.text(), roles));
  };

  const drop = (event: DragEvent<HTMLLabelElement>) => {
    event.preventDefault();
    setIsOver(false);
    void read(event.dataTransfer.files[0]);
  };

  const upload = () => uploadRoster.mutate(members, { onSuccess: () => setList(undefined) });

  const result = uploadRoster.data;
  if (result) {
    return (
      <div className="flex flex-col gap-4">
        <Alert variant="success">
          Added {result.added} and updated {result.updated}. Your team now has{' '}
          {people(result.members_total)}.
        </Alert>
        <Link to="/team" className={`${SECONDARY_ACTION} w-fit`}>
          Back to team audits
        </Link>
      </div>
    );
  }

  return (
    <div className="flex flex-col gap-6">
      <div className="grid gap-8 lg:grid-cols-[410px_1fr] lg:gap-[130px]">
        <section className="flex flex-col gap-6 border border-indigo-600 px-8 py-12 sm:px-10">
          <h2 className="text-[14px] font-semibold text-slate-950">
            Your file must include the following details:
          </h2>
          <ul className="flex flex-col gap-3 text-[12px] text-slate-950">
            <li>Staff’s full name</li>
            <li>Email address</li>
            <li>Department</li>
            <li>Job / Role title</li>
          </ul>
          <a
            href={TEMPLATE_HREF}
            download="staff-list-template.csv"
            className="w-fit text-[13px] font-medium text-indigo-700 underline hover:text-indigo-900"
          >
            Download the template
          </a>
        </section>

        <div className="flex flex-col items-center gap-11">
          <label
            htmlFor={inputId}
            onDragOver={(event) => {
              event.preventDefault();
              setIsOver(true);
            }}
            onDragLeave={() => setIsOver(false)}
            onDrop={drop}
            className={`flex min-h-60 w-full cursor-pointer flex-col items-center justify-center gap-2 rounded-lg border-2 border-dashed px-5 text-center transition-colors has-focus-visible:outline-2 has-focus-visible:outline-offset-2 has-focus-visible:outline-indigo-600 ${
              isOver ? 'border-indigo-600 bg-indigo-50' : 'border-indigo-300 bg-white'
            }`}
          >
            <span className="text-[16px] font-medium text-slate-950">
              {fileName ?? 'Drag file here or click to browse'}
            </span>
            <span className="text-[11px] text-slate-600">
              {fileName ? 'Click to choose another file.' : 'Accepted format: CSV.'}
            </span>
            <input
              id={inputId}
              type="file"
              accept=".csv,text/csv"
              onChange={(event) => void read(event.target.files?.[0])}
              className="sr-only"
            />
          </label>

          <Button
            variant="teal"
            isLoading={uploadRoster.isPending}
            disabled={!list || broken > 0 || members.length === 0}
            onClick={upload}
            className="h-[90px] max-w-[510px] text-[20px]"
          >
            Upload File
          </Button>
        </div>
      </div>

      {uploadRoster.isError && <Alert variant="error">{describeError(uploadRoster.error)}</Alert>}
      {list?.problem && <Alert variant="error">{list.problem}</Alert>}

      {list && list.rows.length > 0 && (
        <>
          {broken > 0 ? (
            <Alert variant="error">
              {broken} {broken === 1 ? 'row needs' : 'rows need'} fixing before you can upload.
            </Alert>
          ) : (
            <p className="text-[15px] text-slate-700">{people(members.length)} ready to upload.</p>
          )}
          <Table
            caption="Staff list preview"
            columns={COLUMNS}
            rows={list.rows}
            getRowKey={(row) => String(row.line)}
          />
        </>
      )}
    </div>
  );
};

export const StaffUpload = () => {
  const data = useQueries({
    queries: [organisationQueries.me(), roleQueries.list()],
    combine: combineResults,
  });

  return (
    <div className="flex w-full max-w-[1440px] flex-col gap-10 px-5 py-10 sm:px-12 lg:px-20 lg:py-16">
      <QueryState query={data} loadingTitle="Loading">
        {([organisation, roles]) => (
          <>
            <header className="flex flex-col gap-4">
              <h1 className="text-[32px] leading-[1.2] text-slate-600 sm:text-[40px]">
                Welcome, {organisation.name}
              </h1>
              <p className="text-[20px] font-semibold text-slate-500 sm:text-[24px]">
                Kindly upload your staff roster below
              </p>
              <p className="max-w-[90ch] text-[14px] text-slate-500">
                Upload a spreadsheet listing each staff member, their department and their role, so
                CareerLine AI can assign the correct test to each person. Use the email each person
                signs in to CareerLine with: an audit only invites people with an account. We check
                every row before anything is uploaded.
              </p>
            </header>
            <Uploader roles={roles} />
          </>
        )}
      </QueryState>
    </div>
  );
};
