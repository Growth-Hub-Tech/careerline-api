import { useState } from 'react';
import { useQuery } from '@tanstack/react-query';
import { LuCheck } from 'react-icons/lu';
import { Alert } from '@careerline/ui/Alert';
import { Button } from '@careerline/ui/Button';
import { ConfirmDialog } from '@careerline/ui/Dialog';
import { QueryState } from '@careerline/ui/PageState';
import { StatusLabel } from '@careerline/ui/StatusLabel';
import { describeError, formatDate } from '@careerline/shared';
import type {
  AssessmentQuestion,
  AssessmentVersion,
  OrgAssessmentDetail,
} from '@careerline/shared';
import { LEVEL_LABELS } from '../../../../lib/tests/catalog';
import {
  assessmentQueries,
  useDeleteQuestion,
  useRegenerateQuestion,
  useSaveSettings,
  useUpdateAssessment,
  useVersionAction,
} from '../../api/assessments';
import {
  ASSESSMENT_TYPES,
  ASSESSMENTS_MANAGE,
  DIFFICULTIES,
  QUESTION_FORMATS,
  VERSION_STATUS,
  formFromSettings,
  settingsFromForm,
} from '../../lib/assessments';
import { useOrganisationCan } from '../../lib/permissions';
import { AssessmentForm } from './AssessmentForm';
import { PreviewDialog } from './PreviewDialog';
import { QuestionDialog } from './QuestionDialog';

interface VersionPanelProps {
  readonly assessment: OrgAssessmentDetail;
  readonly versionId: number;
  // A new draft (from "Edit as a new version") becomes the one on screen
  readonly onVersionCreated: (versionId: number) => void;
}

const Facts = ({ version }: { readonly version: AssessmentVersion }) => {
  const { settings } = version;
  const mix = settings.difficulty ?? { easy: 0, medium: 0, hard: 0 };
  const facts = [
    ['Skills', version.skills.map((skill) => skill.skill_name).join(', ')],
    ['Level', LEVEL_LABELS[settings.expected_level]],
    ['Type', ASSESSMENT_TYPES[settings.assessment_type]],
    [
      'Formats',
      (settings.question_formats ?? []).map((format) => QUESTION_FORMATS[format]).join(', '),
    ],
    ['Questions', String(settings.question_count)],
    ['Difficulty', `${mix.easy}% easy, ${mix.medium}% medium, ${mix.hard}% hard`],
    ['Time limit', `${settings.time_limit_minutes} minutes`],
    ['Pass mark', `${settings.passing_score}%`],
    [
      'Invitations close',
      settings.invitation_deadline ? formatDate(settings.invitation_deadline) : '—',
    ],
    [
      'Available',
      `${settings.available_from ? formatDate(settings.available_from) : 'Now'} to ${
        settings.available_until ? formatDate(settings.available_until) : 'no end date'
      }`,
    ],
  ];
  return (
    <dl className="grid gap-x-6 gap-y-3 rounded-lg border border-slate-200 p-5 sm:grid-cols-2">
      {facts.map(([term, value]) => (
        <div key={term} className="flex flex-col gap-1">
          <dt className="text-[13px] text-slate-600">{term}</dt>
          <dd className="text-[15px] text-slate-950">{value}</dd>
        </div>
      ))}
    </dl>
  );
};

// How a written question is marked: its accepted answers, or its rubric (the organisation only)
const WrittenKey = ({ question }: { readonly question: AssessmentQuestion }) => {
  const accepted = question.accepted ?? [];
  const rubric = question.rubric ?? [];
  const fields = question.fields ?? [];
  if (accepted.length === 0 && rubric.length === 0) return null;
  return (
    <div className="flex flex-col gap-2 rounded-md bg-slate-50 px-3 py-2 text-[14px] text-slate-800">
      {accepted.length > 0 && <p>Accepted answers: {accepted.join(' · ')}</p>}
      {fields.length > 0 && <p>Fields: {fields.map((field) => field.label).join(' · ')}</p>}
      {question.language && <p>Language: {question.language}</p>}
      {rubric.length > 0 && (
        <div className="flex flex-col gap-1">
          <p>Rubric (marked by AI, criterion by criterion):</p>
          <ul className="flex list-disc flex-col gap-1 pl-5">
            {rubric.map((criterion) => (
              <li key={criterion.id}>
                {criterion.description} · {criterion.points}{' '}
                {criterion.points === 1 ? 'point' : 'points'}
              </li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
};

interface QuestionCardProps {
  readonly version: AssessmentVersion;
  readonly question: AssessmentQuestion;
  readonly editable: boolean;
  readonly onEdit: () => void;
}

const QuestionCard = ({ version, question, editable, onEdit }: QuestionCardProps) => {
  const remove = useDeleteQuestion(version.assessment_id, version.version_id);
  const regenerate = useRegenerateQuestion(version.assessment_id, version.version_id);
  const [confirming, setConfirming] = useState(false);
  const skill = version.skills.find((item) => item.skill_id === question.skill_id);
  const error = regenerate.error;

  return (
    <li className="flex flex-col gap-3 rounded-lg border border-slate-200 p-5">
      <div className="flex flex-wrap items-center gap-2 text-[13px] text-slate-600">
        <span className="font-medium text-slate-950">Question {question.position}</span>
        <span>· {skill?.skill_name ?? 'Skill'}</span>
        <span>· {DIFFICULTIES[question.difficulty]}</span>
        <span>· {QUESTION_FORMATS[question.format]}</span>
        <span>· {question.source === 'ai' ? 'Written by AI' : 'Written by your team'}</span>
      </div>
      <p className="text-[16px] whitespace-pre-line text-slate-950">{question.prompt}</p>
      <WrittenKey question={question} />
      <ul className="flex flex-col gap-2">
        {question.options.map((option, index) => {
          const right = question.correct.includes(index);
          return (
            <li
              key={`${index}-${option}`}
              className={`flex items-start gap-2 rounded-md px-3 py-2 text-[15px] ${
                right ? 'bg-green-50 text-green-900' : 'bg-slate-50 text-slate-800'
              }`}
            >
              {right ? (
                <LuCheck aria-label="Right answer" className="mt-1 shrink-0" />
              ) : (
                <span className="w-4 shrink-0" />
              )}
              {option}
            </li>
          );
        })}
      </ul>
      {question.explanation && (
        <p className="text-[14px] text-slate-600">Why: {question.explanation}</p>
      )}
      {editable && (
        <div className="flex flex-wrap gap-2">
          <Button variant="secondary" onClick={onEdit}>
            Edit
          </Button>
          <Button
            variant="secondary"
            isLoading={regenerate.isPending}
            onClick={() => regenerate.mutate(question.question_id)}
          >
            Rewrite with AI
          </Button>
          <Button variant="transparent" onClick={() => setConfirming(true)}>
            Delete
          </Button>
        </div>
      )}
      {error && <Alert variant="error">{describeError(error)}</Alert>}
      <ConfirmDialog
        open={confirming}
        title={`Delete question ${question.position}?`}
        confirmLabel="Delete question"
        isPending={remove.isPending}
        error={remove.error}
        onConfirm={() =>
          remove.mutate(question.question_id, { onSuccess: () => setConfirming(false) })
        }
        onClose={() => setConfirming(false)}
      />
    </li>
  );
};

// One version: its settings, its questions, and the step it can take next
// (draft → generate and review → approve → publish; published ones change through a new draft)
export const VersionPanel = ({ assessment, versionId, onVersionCreated }: VersionPanelProps) => {
  const query = useQuery(assessmentQueries.version(assessment.assessment_id, versionId));
  const canManage = useOrganisationCan(ASSESSMENTS_MANAGE);
  const generate = useVersionAction(assessment.assessment_id, 'generate');
  const approve = useVersionAction(assessment.assessment_id, 'approve');
  const publish = useVersionAction(assessment.assessment_id, 'publish');
  const clone = useVersionAction(assessment.assessment_id, 'clone');
  const saveSettings = useSaveSettings(assessment.assessment_id, versionId);
  const update = useUpdateAssessment(assessment.assessment_id);
  const [editingSettings, setEditingSettings] = useState(false);
  const [editing, setEditing] = useState<AssessmentQuestion | 'new'>();
  const [previewing, setPreviewing] = useState(false);
  const actionError = generate.error ?? approve.error ?? publish.error ?? clone.error;

  return (
    <QueryState query={query} loadingTitle="Loading the version">
      {(version) => {
        const generating = version.generation_status === 'generating';
        const editable = canManage && version.editable && !generating;
        const status = VERSION_STATUS[version.status];

        return (
          <div className="flex flex-col gap-6">
            <div className="flex flex-wrap items-center gap-3">
              <h2 className="text-[20px] font-semibold text-slate-950">
                Version {version.version_no}
              </h2>
              <StatusLabel status={status.tone}>{status.label}</StatusLabel>
              <span className="text-[14px] text-slate-600">
                {version.question_count} questions · {version.attempts} attempts
              </span>
            </div>

            {version.attempts > 0 && (
              <Alert variant="info">
                Candidates have taken this version, so it can no longer change. Edit it as a new
                version instead; past results stay with this one.
              </Alert>
            )}
            {generating && (
              <Alert variant="info">
                The AI is writing the questions. This page updates by itself when it is done.
              </Alert>
            )}
            {version.generation_status === 'failed' && (
              <Alert variant="error">
                The AI could not write the questions
                {version.generation_error ? `: ${version.generation_error}` : '.'} Try again, or add
                questions yourself.
              </Alert>
            )}
            {actionError && <Alert variant="error">{describeError(actionError)}</Alert>}

            <div className="flex flex-wrap gap-3">
              {version.question_count > 0 && (
                <Button variant="secondary" onClick={() => setPreviewing(true)}>
                  Preview as a candidate
                </Button>
              )}
              {canManage && (
                <>
                  {editable && (
                    <>
                      <Button
                        isLoading={generate.isPending}
                        onClick={() => generate.mutate(version.version_id)}
                      >
                        {version.question_count > 0
                          ? 'Write the questions again with AI'
                          : 'Write the questions with AI'}
                      </Button>
                      <Button variant="secondary" onClick={() => setEditing('new')}>
                        Add a question
                      </Button>
                      <Button variant="secondary" onClick={() => setEditingSettings(true)}>
                        Edit settings
                      </Button>
                      <Button
                        variant="secondary"
                        disabled={version.question_count === 0}
                        isLoading={approve.isPending}
                        onClick={() => approve.mutate(version.version_id)}
                      >
                        Approve questions
                      </Button>
                    </>
                  )}
                  {version.status === 'approved' && (
                    <Button
                      isLoading={publish.isPending}
                      onClick={() => publish.mutate(version.version_id)}
                    >
                      Publish and allow invitations
                    </Button>
                  )}
                  {version.status !== 'draft' && (
                    <Button
                      variant="secondary"
                      isLoading={clone.isPending}
                      onClick={() =>
                        clone.mutate(version.version_id, {
                          onSuccess: (draft) => onVersionCreated(draft.version_id),
                        })
                      }
                    >
                      Edit as a new version
                    </Button>
                  )}
                </>
              )}
            </div>

            {editingSettings ? (
              <AssessmentForm
                defaultValues={formFromSettings(
                  assessment.name,
                  assessment.description,
                  version.settings,
                )}
                submitLabel="Save settings"
                onCancel={() => setEditingSettings(false)}
                onSubmit={async (values) => {
                  await update.mutateAsync({
                    name: values.name,
                    description: values.description || null,
                  });
                  await saveSettings.mutateAsync(settingsFromForm(values));
                  setEditingSettings(false);
                }}
              />
            ) : (
              <Facts version={version} />
            )}

            {version.questions.length === 0 ? (
              <p className="text-[15px] text-slate-600">
                No questions yet.{' '}
                {editable && 'Let the AI write them from the settings above, or add your own.'}
              </p>
            ) : (
              <ol className="flex flex-col gap-4">
                {version.questions.map((question) => (
                  <QuestionCard
                    key={question.question_id}
                    version={version}
                    question={question}
                    editable={editable}
                    onEdit={() => setEditing(question)}
                  />
                ))}
              </ol>
            )}

            {previewing && (
              <PreviewDialog
                assessmentId={version.assessment_id}
                versionId={version.version_id}
                onClose={() => setPreviewing(false)}
              />
            )}
            {editing && (
              <QuestionDialog
                version={version}
                question={editing === 'new' ? undefined : editing}
                onClose={() => setEditing(undefined)}
              />
            )}
          </div>
        );
      }}
    </QueryState>
  );
};
