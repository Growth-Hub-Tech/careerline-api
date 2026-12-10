import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { Link, useParams } from 'react-router-dom';
import { Alert } from '@careerline/ui/Alert';
import { Button, LINK_CLASS } from '@careerline/ui/Button';
import { QueryState } from '@careerline/ui/PageState';
import { Select } from '@careerline/ui/Select';
import { Tabs } from '@careerline/ui/Tabs';
import { describeError } from '@careerline/shared';
import type { OrgAssessmentDetail } from '@careerline/shared';
import { assessmentQueries, useArchiveAssessment } from '../api/assessments';
import { InvitationsPanel } from '../components/assessments/InvitationsPanel';
import { ResultsPanel } from '../components/assessments/ResultsPanel';
import { VersionPanel } from '../components/assessments/VersionPanel';
import { ASSESSMENTS_MANAGE, VERSION_STATUS } from '../lib/assessments';
import { useOrganisationCan } from '../lib/permissions';

const Detail = ({ assessment }: { readonly assessment: OrgAssessmentDetail }) => {
  const [versionId, setVersionId] = useState(assessment.latest_version.version_id);
  const canManage = useOrganisationCan(ASSESSMENTS_MANAGE);
  const archive = useArchiveAssessment(assessment.assessment_id);

  return (
    <>
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="flex flex-col gap-2">
          <h1 className="page-title">{assessment.name}</h1>
          {assessment.description && (
            <p className="text-[15px] text-slate-600">{assessment.description}</p>
          )}
          <p className="text-[14px] text-slate-600">
            {assessment.invited} invited · {assessment.completed} completed
            {assessment.archived && ' · Archived'}
          </p>
        </div>
        {canManage && (
          <Button
            variant="secondary"
            isLoading={archive.isPending}
            onClick={() => archive.mutate(!assessment.archived)}
          >
            {assessment.archived ? 'Restore' : 'Archive'}
          </Button>
        )}
      </div>
      {archive.error && <Alert variant="error">{describeError(archive.error)}</Alert>}

      <Tabs
        label="Assessment"
        items={[
          {
            id: 'questions',
            label: 'Questions',
            content: (
              <div className="flex flex-col gap-6 pt-6">
                {assessment.versions.length > 1 && (
                  <div className="w-full sm:w-72">
                    <Select
                      label="Version"
                      options={assessment.versions.map((version) => ({
                        value: String(version.version_id),
                        label: `Version ${version.version_no} (${VERSION_STATUS[version.status].label})`,
                      }))}
                      value={String(versionId)}
                      onChange={(event) => setVersionId(Number(event.target.value))}
                    />
                  </div>
                )}
                <VersionPanel
                  key={versionId}
                  assessment={assessment}
                  versionId={versionId}
                  onVersionCreated={setVersionId}
                />
              </div>
            ),
          },
          {
            id: 'invitations',
            label: 'Invitations',
            content: (
              <div className="pt-6">
                <InvitationsPanel assessment={assessment} />
              </div>
            ),
          },
          {
            id: 'results',
            label: 'Results',
            content: (
              <div className="pt-6">
                <ResultsPanel assessment={assessment} />
              </div>
            ),
          },
        ]}
      />
    </>
  );
};

export const AssessmentDetail = () => {
  const assessmentId = Number(useParams().assessmentId);
  const query = useQuery(assessmentQueries.detail(assessmentId));

  return (
    <div className="flex w-full max-w-[1000px] flex-col gap-8 px-5 py-10 sm:px-20">
      <Link to="/assessments" className={`w-fit text-[14px] ${LINK_CLASS}`}>
        Back to assessments
      </Link>
      <QueryState query={query} loadingTitle="Loading the assessment" redirectOnNotFound>
        {(assessment) => <Detail assessment={assessment} />}
      </QueryState>
    </div>
  );
};
