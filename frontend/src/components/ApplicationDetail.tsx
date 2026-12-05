import { Calendar, Mail, Phone, ShieldAlert, User, Wrench } from "lucide-react";
import type { ApplicationDetailResponse, DecisionChoice } from "../types/models";
import { DecisionPanel } from "./DecisionPanel";
import { DraftPanel } from "./DraftPanel";
import { RuleChecksPanel } from "./RuleChecksPanel";

interface Props {
  detail: ApplicationDetailResponse | null;
  loading: boolean;
  asOfDate: string;
  onSaveDecision: (
    applicationId: string,
    payload: { decision: DecisionChoice; reason: string; reviewer: string },
  ) => Promise<void>;
}

function computeAgeOnDate(dobStr?: string, asOfStr = "2026-12-01"): number | null {
  if (!dobStr) return null;
  const parts = dobStr.split("-").map(Number);
  const ref = asOfStr.split("-").map(Number);
  if (parts.length !== 3 || ref.length !== 3 || parts.some(Number.isNaN)) return null;
  const [y, m, d] = parts;
  const [ry, rm, rd] = ref;
  let age = ry - y;
  if (rm < m || (rm === m && rd < d)) age -= 1;
  return age;
}

export function ApplicationDetail({ detail, loading, asOfDate, onSaveDecision }: Props) {
  if (loading) {
    return (
      <div className="flex h-full items-center justify-center p-10 text-sm text-slate-500">
        Loading application details...
      </div>
    );
  }
  if (!detail) {
    return (
      <div className="flex h-full items-center justify-center p-10 text-sm text-slate-500">
        Select an application from the list to review.
      </div>
    );
  }

  const app = detail.application;
  const applicant = app.applicant || { name: "Unknown" };
  const computedAge = computeAgeOnDate(applicant.date_of_birth, asOfDate);
  const ageMismatch =
    computedAge !== null && applicant.stated_age !== undefined && applicant.stated_age !== computedAge;

  return (
    <div className="space-y-5 p-6">
      {/* Applicant Header */}
      <header className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm">
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="rounded bg-slate-900 px-2 py-0.5 font-mono text-xs font-semibold text-white">
                {detail.application_id}
              </span>
              <span className="rounded bg-slate-100 px-2 py-0.5 text-xs font-medium text-slate-700 uppercase">
                {app.channel || "unknown"}
              </span>
              <span className="text-xs text-slate-500">Submitted {app.submitted_at}</span>
            </div>
            <h2 className="mt-2 text-xl font-bold text-slate-900">{applicant.name}</h2>
          </div>

          <div className="flex flex-wrap gap-1.5">
            {(app.requested_areas || []).map((area) => (
              <span
                key={area}
                className="inline-flex items-center gap-1 rounded-md border border-slate-300 bg-slate-50 px-2.5 py-1 font-mono text-xs font-semibold text-slate-800"
              >
                <Wrench className="h-3 w-3 text-slate-500" />
                {area}
              </span>
            ))}
          </div>
        </div>

        <div className="mt-4 grid grid-cols-1 gap-3 border-t border-slate-100 pt-4 text-xs text-slate-700 md:grid-cols-2 lg:grid-cols-3">
          <div className="flex items-center gap-2">
            <Mail className="h-3.5 w-3.5 text-slate-400" />
            <span>{applicant.email || <em className="text-slate-400">No email</em>}</span>
          </div>
          <div className="flex items-center gap-2">
            <Phone className="h-3.5 w-3.5 text-slate-400" />
            <span>{applicant.phone || <em className="text-slate-400">No phone</em>}</span>
          </div>
          <div className="flex items-center gap-2">
            <Calendar className="h-3.5 w-3.5 text-slate-400" />
            <span>
              DOB: {applicant.date_of_birth || "Missing"}
              {computedAge !== null ? ` (Age ${computedAge} on ${asOfDate})` : ""}
              {ageMismatch && (
                <span className="ml-1.5 rounded bg-rose-100 px-1.5 py-0.5 font-semibold text-rose-800">
                  stated_age={applicant.stated_age}
                </span>
              )}
            </span>
          </div>
        </div>

        {(app.guardian || app.emergency_contact) && (
          <div className="mt-3 grid grid-cols-1 gap-3 border-t border-slate-100 pt-3 text-xs text-slate-600 md:grid-cols-2">
            {app.guardian && (
              <div className="flex items-start gap-2">
                <User className="mt-0.5 h-3.5 w-3.5 text-slate-400" />
                <div>
                  <span className="font-semibold text-slate-800">Guardian:</span> {app.guardian.name || "Unnamed"} (
                  {app.guardian.relationship || "guardian"}) • {app.guardian.phone || app.guardian.email || "no contact"}
                </div>
              </div>
            )}
            {app.emergency_contact && (
              <div className="flex items-start gap-2">
                <ShieldAlert className="mt-0.5 h-3.5 w-3.5 text-slate-400" />
                <div>
                  <span className="font-semibold text-slate-800">Emergency Contact:</span>{" "}
                  {app.emergency_contact.name || "Unknown"} ({app.emergency_contact.relationship || "contact"}) •{" "}
                  {app.emergency_contact.phone || "no phone"}
                </div>
              </div>
            )}
          </div>
        )}
      </header>

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        {/* Left column: Raw Application + Deterministic Rules + Draft */}
        <div className="space-y-5 xl:col-span-7">
          <section className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm space-y-4">
            <h3 className="text-sm font-semibold text-slate-900">Applicant Submission Details</h3>

            <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
              <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
                <div className="text-[11px] font-semibold tracking-wide text-slate-500 uppercase">Experience</div>
                <p className="mt-1 whitespace-pre-wrap break-words text-xs leading-relaxed text-slate-800 max-h-40 overflow-y-auto">
                  {app.experience ? app.experience : <em className="text-slate-400">(empty)</em>}
                </p>
              </div>
              <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
                <div className="text-[11px] font-semibold tracking-wide text-slate-500 uppercase">Project Idea</div>
                <p className="mt-1 whitespace-pre-wrap break-words text-xs leading-relaxed text-slate-800 max-h-40 overflow-y-auto">
                  {app.project_idea ? app.project_idea : <em className="text-slate-400">(empty)</em>}
                </p>
              </div>
            </div>

            <div className="grid grid-cols-1 gap-4 md:grid-cols-2 text-xs">
              <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
                <div className="text-[11px] font-semibold tracking-wide text-slate-500 uppercase">
                  Availability ({app.availability?.timezone || "No timezone"})
                </div>
                {app.availability?.windows && app.availability.windows.length > 0 ? (
                  <ul className="mt-1.5 space-y-1 text-slate-700">
                    {app.availability.windows.map((w, i) => (
                      <li key={i} className="font-mono">
                        {w.day} {w.from} - {w.to}
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-1 italic text-slate-400">No structured windows</p>
                )}
                {app.availability?.notes && (
                  <p className="mt-1.5 text-slate-600">Notes: {app.availability.notes}</p>
                )}
              </div>

              <div className="rounded-lg border border-slate-100 bg-slate-50 p-3">
                <div className="text-[11px] font-semibold tracking-wide text-slate-500 uppercase">
                  Completed Inductions
                </div>
                {app.inductions && app.inductions.length > 0 ? (
                  <ul className="mt-1.5 space-y-1 text-slate-700">
                    {app.inductions.map((ind, i) => (
                      <li key={i} className="font-mono">
                        {ind.induction} ({ind.completed_on})
                      </li>
                    ))}
                  </ul>
                ) : (
                  <p className="mt-1 italic text-slate-400">None on record</p>
                )}
              </div>
            </div>
          </section>

          <RuleChecksPanel ruleChecks={detail.rule_checks} />
          <DraftPanel draft={detail.draft} />
        </div>

        {/* Right column: Human Staff Decision */}
        <div className="xl:col-span-5">
          <div className="sticky top-6">
            <DecisionPanel
              applicationId={detail.application_id}
              currentDecision={detail.decision}
              history={detail.decision_history}
              onSave={(payload) => onSaveDecision(detail.application_id, payload)}
            />
          </div>
        </div>
      </div>
    </div>
  );
}
