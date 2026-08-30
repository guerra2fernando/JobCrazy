// CareerAgent — Shared TypeScript types (aligned to backend Pydantic models)

export interface WorkExperience {
  id: string;
  company: string;
  title: string;
  location: string;
  start_date: string;
  end_date?: string | null;
  is_current: boolean;
  bullet_points: string[];
  technologies: string[];
  verified: boolean;
}

export interface Education {
  id: string;
  institution: string;
  degree: string;
  field_of_study: string;
  start_year: number;
  end_year?: number | null;
  gpa?: string | null;
  verified: boolean;
}

export interface Certification {
  id: string;
  name: string;
  issuing_organization: string;
  issue_date: string;
  credential_id?: string | null;
  verified: boolean;
}

export interface WorkAuthorization {
  status: string;
  country: string;
  requires_sponsorship: boolean;
  notes?: string | null;
}

export interface CandidatePreferences {
  target_titles: string[];
  desired_locations: string[];
  remote_preference: "remote_only" | "hybrid" | "onsite_ok";
  min_salary?: number | null;
  max_salary?: number | null;
  target_industries: string[];
  work_authorization: WorkAuthorization;
  max_applications_per_day: number;
  exclude_companies: string[];
}

export interface UserProfile {
  id: string;
  full_name: string;
  email: string;
  phone: string;
  linkedin_url?: string | null;
  github_url?: string | null;
  portfolio_url?: string | null;
  location: string;
  summary?: string | null;
  work_experiences: WorkExperience[];
  education: Education[];
  certifications: Certification[];
  skills: string[];
  preferences: CandidatePreferences;
  custom_qa_facts: Record<string, string>;
}

export type JobStatus =
  | "DISCOVERED"
  | "SCORED"
  | "PREPARED"
  | "APPLIED"
  | "SKIPPED"
  | "REJECTED";

export type JobSource = "greenhouse" | "lever" | "ashby" | "linkedin" | "indeed" | "direct";

export interface JobCompany {
  name: string;
  normalized_name: string;
  domain?: string | null;
  description?: string | null;
  industry?: string | null;
}

export interface JobTitle {
  raw: string;
  normalized: string;
}

export interface JobLocation {
  raw: string;
  city?: string | null;
  state?: string | null;
  country?: string | null;
  is_remote: boolean;
}

export interface JobCompensation {
  salary_min?: number | null;
  salary_max?: number | null;
  currency: string;
  pay_period: "yearly" | "hourly";
}

export interface JobPosting {
  id?: string | null;
  job_hash: string;
  source: JobSource;
  source_job_id?: string | null;
  url: string;
  company: JobCompany;
  title: JobTitle;
  location: JobLocation;
  compensation?: JobCompensation | null;
  description: string;
  requirements: string[];
  posted_at?: string | null;
  discovered_at: string;
  status: JobStatus;
  created_at: string;
}

export interface JobListResponse {
  jobs: JobPosting[];
  total: number;
  page: number;
  page_size: number;
  has_more: boolean;
}

export interface JobStatsResponse {
  total: number;
  by_status: Record<string, number>;
  by_source: Record<string, number>;
  discovered_today: number;
}

export interface ScoreBreakdown {
  skill_match: number;
  experience_match: number;
  seniority_match: number;
  industry_match: number;
  location_match: number;
  salary_match: number;
}

export type ScoringRecommendation = "AUTO_APPLY" | "REVIEW" | "SKIP";

export interface JobScoreDocument {
  id?: string | null;
  job_id: string;
  profile_id?: string | null;
  overall_score: number;
  interview_probability: number;
  breakdown: ScoreBreakdown;
  reasons: string[];
  missing_requirements: string[];
  red_flags: string[];
  recommendation: ScoringRecommendation;
  model_used: string;
  scored_at: string;
}

export type ApplicationStatus =
  | "QUEUED"
  | "TAILORING"
  | "VALIDATING"
  | "PREPARED"
  | "NEEDS_ATTENTION"
  | "SUBMITTED"
  | "FAILED";

export interface FactCheckResult {
  passed: boolean;
  flagged_hallucinations: string[];
  verified_claims_count: number;
  confidence_score: number;
  reasoning: string;
  validated_at: string;
}

export interface CvVersion {
  version_id: string;
  s3_key?: string | null;
  markdown_content: string;
  content_hash: string;
  emphasized_keywords: string[];
}

export interface CoverLetter {
  s3_key?: string | null;
  text: string;
}

export interface Application {
  id?: string | null;
  job_id: string;
  profile_id?: string | null;
  user_id: string;
  status: ApplicationStatus;
  cv_version?: CvVersion | null;
  cover_letter?: CoverLetter | null;
  fact_check_result?: FactCheckResult | null;
  retry_count: number;
  created_at: string;
  updated_at: string;
}

export interface ApplicationListResponse {
  applications: Application[];
  total: number;
  page: number;
  page_size: number;
  has_more: boolean;
}

export interface ReviewItem {
  id: string;
  application_id: string;
  job_id: string;
  company: string;
  job_title: string;
  question_text: string;
  question_context?: string | null;
  field_type: string;
  status: "UNKNOWN_ANSWER" | "RESOLVED" | "SKIPPED";
  user_provided_answer?: string | null;
  remember_for_future: boolean;
  created_at: string;
  resolved_at?: string | null;
}

export interface UserPublic {
  id: string;
  email: string;
  full_name: string;
  is_active: boolean;
  created_at: string;
}
