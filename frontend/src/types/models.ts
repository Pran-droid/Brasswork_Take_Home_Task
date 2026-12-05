export type DecisionChoice = "book_induction" | "ask_more_info" | "decline";

export type RuleResult = "pass" | "fail" | "unclear";

export interface DashboardStats {
  total: number;
  pending: number;
  book_induction: number;
  ask_more_info: number;
  decline: number;
  needs_review: number;
  rejected: number;
  superseded: number;
}

export interface ApplicationSummary {
  application_id: string;
  submitted_at: string;
  channel: string;
  applicant_name: string;
  email: string;
  phone: string;
  requested_areas: string[];
  tags: string[];
  summary: string;
  needs_review: boolean;
  drafted_by: string;
  model: string;
  decision: DecisionChoice | null;
  decision_reason: string;
  reviewer: string;
  decision_updated_at: string;
  blocking_fail_count: number;
  fail_count: number;
  unclear_count: number;
  pass_count: number;
}

export interface RuleCheck {
  area_id: string;
  check: "area_open" | "age" | "induction" | "availability";
  result: RuleResult;
  detail: string;
}

export interface DraftData {
  application_id: string;
  is_draft: true;
  tags: string[];
  summary: string;
  suggested_areas: Array<{ area_id: string; reason: string }>;
  evidence: Array<{ field: string; quote: string }>;
  questions_for_staff: string[];
  needs_review: boolean;
  review_reasons: string[];
  drafted_by: string;
  model: string;
}

export interface StaffDecision {
  decision: DecisionChoice;
  reason: string;
  reviewer: string;
  updated_at: string;
}

export interface DecisionHistoryEntry {
  id: number;
  decision: DecisionChoice;
  reason: string;
  reviewer: string;
  changed_at: string;
}

export interface RawApplication {
  application_id: string;
  submitted_at: string;
  channel: string;
  applicant: {
    name: string;
    email?: string;
    phone?: string;
    date_of_birth?: string;
    stated_age?: number;
  };
  guardian?: {
    name?: string;
    email?: string;
    phone?: string;
    relationship?: string;
  } | null;
  requested_areas: string[];
  availability?: {
    timezone?: string | null;
    windows?: Array<{ day: string; from: string; to: string }>;
    notes?: string;
  };
  experience?: string;
  project_idea?: string;
  inductions?: Array<{ induction: string; completed_on: string }>;
  emergency_contact?: {
    name?: string;
    phone?: string;
    relationship?: string;
  };
}

export interface ApplicationDetailResponse {
  application_id: string;
  line_number: number;
  application: RawApplication;
  rule_checks: RuleCheck[];
  draft: DraftData | null;
  decision: StaffDecision | null;
  decision_history: DecisionHistoryEntry[];
}

export interface MetaResponse {
  allowed_tags: string[];
  as_of: string;
  slot_timezone: string;
  areas: Record<
    string,
    {
      area_id: string;
      name: string;
      status: string;
      min_age: number;
      guardian_below: number;
      induction: string;
    }
  >;
  rejected: Array<{ line_number: number; application_id: string; reason: string }>;
  superseded: Array<{ application_id: string; replaced_by: string }>;
}

export interface FilterState {
  search: string;
  area: string;
  rule_status: string;
  needs_review: string;
  decision_status: string;
  tag: string;
}
