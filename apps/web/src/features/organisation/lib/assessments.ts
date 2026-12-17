import type {
  AssessmentQuestionFormat,
  AssessmentSettings,
  AssessmentVersionSummary,
  CandidateResult,
} from '@careerline/shared';
import type { Status } from '@careerline/ui/StatusLabel';
import type { AssessmentFormData, AssessmentFormValues } from '@careerline/validation';
import { LEVEL_LABELS } from '../../../lib/tests/catalog';

export const ASSESSMENT_TYPES: Record<AssessmentSettings['assessment_type'], string> = {
  screening: 'Screening',
  skills_check: 'Skills check',
  certification: 'Certification',
  practice: 'Practice',
};

export const QUESTION_FORMATS: Record<AssessmentQuestionFormat, string> = {
  single_choice: 'Single choice',
  multiple_choice: 'Multiple choice',
  true_false: 'True or false',
  short_text: 'Short answer',
  long_text: 'Written answer',
  scenario: 'Scenario',
  structured: 'Structured answer',
  code: 'Code',
};

export const DIFFICULTIES = { easy: 'Easy', medium: 'Medium', hard: 'Hard' } as const;

export const VERSION_STATUS: Record<
  AssessmentVersionSummary['status'],
  { readonly label: string; readonly tone: Status }
> = {
  draft: { label: 'Draft', tone: 'neutral' },
  approved: { label: 'Approved', tone: 'info' },
  published: { label: 'Published', tone: 'success' },
  retired: { label: 'Retired', tone: 'neutral' },
};

export const ASSESSMENTS_MANAGE = 'organisation.assessments.manage';

// <input type="datetime-local"> works in local time without a zone; the API takes ISO times
const toLocalInput = (iso: string | null | undefined) => {
  if (!iso) return '';
  const date = new Date(iso);
  const offset = date.getTimezoneOffset() * 60_000;
  return new Date(date.getTime() - offset).toISOString().slice(0, 16);
};

const toIso = (local: string) => (local ? new Date(local).toISOString() : null);

export const formFromSettings = (
  name: string,
  description: string | null,
  settings?: AssessmentSettings,
): AssessmentFormValues => ({
  name,
  description: description ?? '',
  skillIds: settings?.skill_ids ?? [],
  expectedLevel: settings?.expected_level ?? 'MID',
  assessmentType: settings?.assessment_type ?? 'skills_check',
  questionFormats: settings?.question_formats ?? ['single_choice'],
  questionCount: String(settings?.question_count ?? 20),
  easy: String(settings?.difficulty?.easy ?? 30),
  medium: String(settings?.difficulty?.medium ?? 50),
  hard: String(settings?.difficulty?.hard ?? 20),
  timeLimitMinutes: String(settings?.time_limit_minutes ?? 30),
  passingScore: String(settings?.passing_score ?? 60),
  instructions: settings?.instructions ?? '',
  invitationDeadline: toLocalInput(settings?.invitation_deadline),
  availableFrom: toLocalInput(settings?.available_from),
  availableUntil: toLocalInput(settings?.available_until),
  allowPublicSharing: settings?.allow_public_sharing ?? false,
  cameraCheck: settings?.monitoring?.camera_check ?? 'off',
  fullscreen: settings?.monitoring?.fullscreen ?? 'off',
  trackVisibility: settings?.monitoring?.track_visibility ?? true,
  trackClipboard: settings?.monitoring?.track_clipboard ?? true,
  warnFrom: String(settings?.monitoring?.thresholds?.warn_from ?? 1),
  flagAfter: String(settings?.monitoring?.thresholds?.flag_after ?? 5),
  thresholdAction: settings?.monitoring?.thresholds?.action ?? 'flag_for_review',
});

export const settingsFromForm = (values: AssessmentFormData): AssessmentSettings => ({
  skill_ids: values.skillIds,
  expected_level: values.expectedLevel,
  assessment_type: values.assessmentType,
  question_formats: values.questionFormats,
  question_count: values.questionCount,
  difficulty: { easy: values.easy, medium: values.medium, hard: values.hard },
  time_limit_minutes: values.timeLimitMinutes,
  passing_score: values.passingScore,
  instructions: values.instructions || null,
  invitation_deadline: toIso(values.invitationDeadline),
  available_from: toIso(values.availableFrom),
  available_until: toIso(values.availableUntil),
  allow_public_sharing: values.allowPublicSharing,
  monitoring: {
    consent_required: true,
    camera_check: values.cameraCheck,
    fullscreen: values.fullscreen,
    track_visibility: values.trackVisibility,
    track_clipboard: values.trackClipboard,
    thresholds: {
      warn_from: values.warnFrom,
      flag_after: values.flagAfter,
      action: values.thresholdAction,
    },
  },
});

export const THRESHOLD_ACTIONS: Record<AssessmentFormData['thresholdAction'], string> = {
  none: 'Only record the events',
  flag_for_review: 'Flag for a person to review',
  disqualify: 'Flag; a reviewer who upholds it disqualifies',
};

export const MIN_COMPARED = 2;
export const MAX_COMPARED = 4;

/** The results to compare from `?ids=4,2`: distinct positive ids in the order given, at most
 * MAX_COMPARED. */
export const compareIds = (raw: string | null): number[] =>
  [
    ...new Set(
      (raw ?? '')
        .split(',')
        .map(Number)
        .filter((id) => Number.isInteger(id) && id > 0),
    ),
  ].slice(0, MAX_COMPARED);

type SkillScore = CandidateResult['skills'][number];

// "40% · shown Beginner · claimed Mid": the measured level always, the claim only if made
export const skillLine = (skill: SkillScore): string =>
  [
    `${Math.round(skill.percentage)}%`,
    skill.demonstrated_level && `shown ${LEVEL_LABELS[skill.demonstrated_level]}`,
    skill.claimed_level && `claimed ${LEVEL_LABELS[skill.claimed_level]}`,
  ]
    .filter(Boolean)
    .join(' · ');
