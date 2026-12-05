import type {
  ApplicationDetailResponse,
  ApplicationSummary,
  DashboardStats,
  DecisionChoice,
  FilterState,
  MetaResponse,
} from "../types/models";

export async function fetchMeta(): Promise<MetaResponse> {
  const res = await fetch("/api/meta");
  if (!res.ok) throw new Error(`Failed to load metadata (${res.status})`);
  return res.json();
}

export async function fetchApplications(
  filters: FilterState,
): Promise<{ items: ApplicationSummary[]; stats: DashboardStats }> {
  const params = new URLSearchParams();
  if (filters.search.trim()) params.set("search", filters.search.trim());
  if (filters.area) params.set("area", filters.area);
  if (filters.rule_status) params.set("rule_status", filters.rule_status);
  if (filters.needs_review) params.set("needs_review", filters.needs_review);
  if (filters.decision_status) params.set("decision_status", filters.decision_status);
  if (filters.tag) params.set("tag", filters.tag);

  const qs = params.toString();
  const res = await fetch(`/api/applications${qs ? `?${qs}` : ""}`);
  if (!res.ok) throw new Error(`Failed to fetch applications (${res.status})`);
  return res.json();
}

export async function fetchApplicationDetail(
  applicationId: string,
): Promise<ApplicationDetailResponse> {
  const res = await fetch(`/api/applications/${encodeURIComponent(applicationId)}`);
  if (!res.ok) throw new Error(`Failed to load application (${res.status})`);
  return res.json();
}

export async function saveStaffDecision(
  applicationId: string,
  payload: { decision: DecisionChoice; reason: string; reviewer: string },
): Promise<ApplicationDetailResponse> {
  const res = await fetch(`/api/applications/${encodeURIComponent(applicationId)}/decision`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(payload),
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: "Failed to save decision" }));
    throw new Error(err.detail || `Error (${res.status})`);
  }
  return res.json();
}
