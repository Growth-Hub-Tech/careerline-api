import type { components } from './schema';

type Schemas = components['schemas'];

export type RegisterRequest = Schemas['RegisterRequest'];
export type Account = Schemas['Account'];
export type AccountUpdate = Schemas['AccountUpdate'];
export type ChangePasswordRequest = Schemas['ChangePasswordRequest'];
export type TokenResponse = Schemas['TokenResponse'];
export type Acknowledgement = Schemas['Acknowledgement'];
export type Features = Schemas['Features'];
export type Referral = Schemas['Referral'];
export type AdminAccount = Schemas['AdminAccount'];
export type AdminFeatureFlag = Schemas['AdminFeatureFlag'];
export type AdminFeatureFlagUpdate = Schemas['AdminFeatureFlagUpdate'];
export type AuditEntry = Schemas['AuditEntry'];
export type AuditEntryPage = Schemas['Page_AuditEntry_'];
export type ReferralCreate = Schemas['ReferralCreate'];
export type OrganisationUpdate = Schemas['OrganisationUpdate'];
export type OrganisationProfile = Schemas['OrganisationProfile'];
export type IntakeQuestionnaire = Schemas['IntakeQuestionnaire'];
export type IntakeQuestion = Schemas['IntakeQuestion'];
export type IntakeSubmission = Schemas['IntakeSubmission'];
export type BeginnerPath = Schemas['BeginnerPath'];
export type Programme = Schemas['Programme'];
export type ProgrammeClick = Schemas['ProgrammeClick'];
export type ProgrammeClickRequest = Schemas['ProgrammeClickRequest'];
export type ProgrammeSummary = Schemas['ProgrammeSummary'];
export type ProgrammePage = Schemas['Page_ProgrammeSummary_'];
export type Money = Schemas['Money'];
export type Profile = Schemas['Profile'];
export type ProfileUpdate = Schemas['ProfileUpdate'];
export type Plan = Schemas['Plan'];
export type CreditPack = Schemas['CreditPack'];
export type Checkout = Schemas['Checkout'];
export type CheckoutRequest = Schemas['CheckoutRequest'];
export type SubscribeRequest = Schemas['SubscribeRequest'];
export type Payment = Schemas['Payment'];
export type PaymentPage = Schemas['Page_Payment_'];
export type Credits = Schemas['Credits'];
export type CreditTransaction = Schemas['CreditTransaction'];
export type Consent = Schemas['Consent'];
export type ConsentChange = Schemas['ConsentChange'];
export type Consents = Schemas['Consents'];
export type DataExport = Schemas['DataExport'];
export type AccountDeletion = Schemas['AccountDeletion'];
export type AccountDeletionRequest = Schemas['AccountDeletionRequest'];
export type Budget = NonNullable<Profile['budget']>;

export type LevelName = Schemas['LevelName'];
export type AssessmentSummary = Schemas['AssessmentSummary'];
export type AssessmentPage = Schemas['Page_AssessmentSummary_'];
export type AssessmentDetail = Schemas['AssessmentDetail'];
export type AssessmentAccess = Schemas['AssessmentAccess'];
export type ResultSummary = Schemas['ResultSummary'];
export type ResultPage = Schemas['Page_ResultSummary_'];
export type ResultDetail = Schemas['ResultDetail'];
export type ResultRecommendation = Schemas['ResultRecommendation'];
export type SubskillScore = Schemas['SubskillScore'];
export type ResultReport = Schemas['Report'];
export type Candidate = Schemas['Candidate'];
export type CandidateCreate = Schemas['CandidateCreate'];
export type CandidatePage = Schemas['Page_Candidate_'];
export type CandidateReport = Schemas['CandidateReport'];
export type CandidateTestResult = Schemas['CandidateTestResult'];
export type Invitation = Schemas['Invitation'];
export type InvitationCreate = Schemas['InvitationCreate'];
export type InvitationPage = Schemas['Page_Invitation_'];
export type InvitationPublic = Schemas['InvitationPublic'];
export type InvitationPublicPage = Schemas['Page_InvitationPublic_'];
export type Organisation = Schemas['Organisation'];
export type OrganisationUser = Schemas['OrganisationUser'];
export type OrganisationUserList = Schemas['OrganisationUserList'];
export type OrganisationRole = OrganisationUser['role'];
export type TeamMember = Schemas['TeamMember'];
export type TeamMemberCreate = Schemas['TeamMemberCreate'];
export type TeamMemberPage = Schemas['Page_TeamMember_'];
export type RosterResult = Schemas['RosterResult'];
export type Audit = Schemas['Audit'];
export type AuditCreate = Schemas['AuditCreate'];
export type AuditRetest = Schemas['AuditRetest'];
export type AuditDeltas = Schemas['AuditDeltas'];
export type MemberDelta = Schemas['MemberDelta'];
export type AuditSummary = Schemas['AuditSummary'];
export type AuditPage = Schemas['Page_AuditSummary_'];
export type Benchmark = Schemas['Benchmark'];
export type Heatmap = Schemas['Heatmap'];
export type HeatmapCell = Schemas['HeatmapCell'];
export type HeatmapGrouping = Heatmap['group_by'];
export type Target = Schemas['Target'];
export type TargetSet = Schemas['TargetSet'];
export type Targets = Schemas['Targets'];
export type RoleSummary = Schemas['RoleSummary'];
export type RolePage = Schemas['Page_RoleSummary_'];
export type Role = Schemas['Role'];
export type RoleSkill = Schemas['RoleSkill'];
export type SkillHistory = Schemas['SkillHistory'];
export type Subscription = Schemas['Subscription'];

export interface Skill {
  readonly skill_id: number;
  readonly skill_name: string;
  readonly category: string;
  readonly description: string;
}

export interface SkillsPage {
  readonly skills: readonly Skill[];
  readonly total: number;
  readonly limit: number;
  readonly offset: number;
}

export type AttemptState = Schemas['AttemptState'];
export type AnswerRequest = Schemas['AnswerRequest'];
export type AttemptReview = Schemas['AttemptReview'];
export type ReviewItem = Schemas['ReviewItem'];
export type SkillProfile = Schemas['SkillProfile'];
export type JobTitle = Schemas['JobTitleItem'];
export type JobTitleList = Schemas['JobTitleList'];

// Organisation assessments: the builder, invitations to them, taking them and their results
export type AssessmentSettings = Schemas['AssessmentSettings'];
export type OrgAssessmentCreate = Schemas['AssessmentCreate'];
export type OrgAssessmentUpdate = Schemas['AssessmentUpdate'];
export type OrgAssessmentSummary = Schemas['OrgAssessmentSummary'];
export type OrgAssessmentPage = Schemas['Page_OrgAssessmentSummary_'];
export type OrgAssessmentDetail = Schemas['OrgAssessmentDetail'];
export type AssessmentVersionSummary = Schemas['VersionSummary'];
export type AssessmentVersion = Schemas['VersionDetail'];
export type AssessmentQuestion = Schemas['QuestionOut'];
export type AssessmentQuestionInput = Schemas['QuestionIn'];
export type AssessmentQuestionFormat = AssessmentQuestionInput['format'];
export type AssessmentInvitationCreate = Schemas['AssessmentInvitationCreate'];
export type BulkInvitationCreate = Schemas['BulkInvitationCreate'];
export type BulkInvitationResult = Schemas['BulkInvitationResult'];
export type CandidateResult = Schemas['CandidateResult'];
export type CandidateResultPage = Schemas['Page_CandidateResult_'];
export type CandidateResultDetail = Schemas['CandidateResultDetail'];
export type AssessmentAttemptState = Schemas['AssessmentAttemptState'];
export type AssessmentAnswerSave = Schemas['AnswerSave'];
export type ConsentRequirement = Schemas['ConsentRequirement'];
export type InvitationAccept = Schemas['InvitationAccept'];

// Sharing and verifying a result
export type ResultSharing = Schemas['ResultSharing'];
export type ResultSharingUpdate = Schemas['ResultSharingUpdate'];
export type VerifiedResult = Schemas['VerifiedResult'];
