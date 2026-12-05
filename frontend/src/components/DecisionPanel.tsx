import { useEffect, useState } from "react";
import { Check, Clock, History, MessageSquareWarning, UserCheck, XOctagon } from "lucide-react";
import type { DecisionChoice, DecisionHistoryEntry, StaffDecision } from "../types/models";

interface Props {
  applicationId: string;
  currentDecision: StaffDecision | null;
  history: DecisionHistoryEntry[];
  onSave: (payload: { decision: DecisionChoice; reason: string; reviewer: string }) => Promise<void>;
}

const DECISION_OPTIONS: Array<{
  value: DecisionChoice;
  label: string;
  hint: string;
  icon: typeof Check;
  activeClass: string;
}> = [
  {
    value: "book_induction",
    label: "Book an induction",
    hint: "Applicant satisfies rules or is ready to schedule safety induction.",
    icon: UserCheck,
    activeClass: "border-emerald-500 bg-emerald-50 text-emerald-900 ring-1 ring-emerald-500",
  },
  {
    value: "ask_more_info",
    label: "Ask for more information",
    hint: "Need clarification on availability, guardian, or project scope.",
    icon: MessageSquareWarning,
    activeClass: "border-amber-500 bg-amber-50 text-amber-900 ring-1 ring-amber-500",
  },
  {
    value: "decline",
    label: "Decline",
    hint: "Cannot admit right now (reason required).",
    icon: XOctagon,
    activeClass: "border-rose-500 bg-rose-50 text-rose-900 ring-1 ring-rose-500",
  },
];

export const DECISION_BADGE: Record<DecisionChoice, { label: string; classes: string }> = {
  book_induction: { label: "Book Induction", classes: "bg-emerald-100 text-emerald-900 border-emerald-200" },
  ask_more_info: { label: "Ask More Info", classes: "bg-amber-100 text-amber-900 border-amber-200" },
  decline: { label: "Declined", classes: "bg-rose-100 text-rose-900 border-rose-200" },
};

export function DecisionPanel({ applicationId, currentDecision, history, onSave }: Props) {
  const [choice, setChoice] = useState<DecisionChoice>(currentDecision?.decision ?? "book_induction");
  const [reason, setReason] = useState<string>(currentDecision?.reason ?? "");
  const [reviewer, setReviewer] = useState<string>(
    () => currentDecision?.reviewer || localStorage.getItem("brasswork_reviewer") || "staff",
  );
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [savedNotice, setSavedNotice] = useState(false);

  useEffect(() => {
    setChoice(currentDecision?.decision ?? "book_induction");
    setReason(currentDecision?.reason ?? "");
    if (currentDecision?.reviewer) {
      setReviewer(currentDecision.reviewer);
    }
    setError(null);
    setSavedNotice(false);
  }, [applicationId, currentDecision]);

  async function handleSubmit(e: React.FormEvent) {
    e.preventDefault();
    setError(null);
    setSavedNotice(false);

    if (choice === "decline" && !reason.trim()) {
      setError("Please enter a clear reason before declining an application.");
      return;
    }

    const cleanReviewer = reviewer.trim() || "staff";
    localStorage.setItem("brasswork_reviewer", cleanReviewer);

    setSaving(true);
    try {
      await onSave({ decision: choice, reason: reason.trim(), reviewer: cleanReviewer });
      setSavedNotice(true);
    } catch (err) {
      setError(err instanceof Error ? err.message : "Failed to save decision");
    } finally {
      setSaving(false);
    }
  }

  return (
    <section className="rounded-xl border-2 border-slate-800/15 bg-white shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-200 bg-slate-900 px-5 py-3.5 text-white rounded-t-[10px]">
        <div className="flex items-center gap-2">
          <UserCheck className="h-4 w-4 text-emerald-400" />
          <h3 className="text-sm font-semibold">Staff Decision (Human Action)</h3>
        </div>
        {currentDecision ? (
          <span
            className={`rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${DECISION_BADGE[currentDecision.decision].classes}`}
          >
            Current: {DECISION_BADGE[currentDecision.decision].label}
          </span>
        ) : (
          <span className="rounded-full bg-slate-700 px-2.5 py-0.5 text-[11px] font-medium text-slate-200">
            Pending Staff Review
          </span>
        )}
      </div>

      <form onSubmit={handleSubmit} className="space-y-4 p-5">
        <div>
          <label className="block text-xs font-semibold text-slate-700">Reviewer Name</label>
          <input
            type="text"
            value={reviewer}
            onChange={(e) => setReviewer(e.target.value)}
            placeholder="e.g. Saket / staff"
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-1.5 text-sm focus:border-slate-900 focus:outline-none"
          />
        </div>

        <div className="space-y-2">
          <span className="block text-xs font-semibold text-slate-700">Select Decision</span>
          {DECISION_OPTIONS.map((opt) => {
            const Icon = opt.icon;
            const active = choice === opt.value;
            return (
              <button
                key={opt.value}
                type="button"
                onClick={() => {
                  setChoice(opt.value);
                  setError(null);
                  setSavedNotice(false);
                }}
                className={`flex w-full items-start gap-3 rounded-lg border p-3 text-left transition ${
                  active ? opt.activeClass : "border-slate-200 bg-white hover:bg-slate-50"
                }`}
              >
                <Icon className="mt-0.5 h-4 w-4 shrink-0" />
                <div>
                  <div className="text-sm font-semibold">{opt.label}</div>
                  <div className="text-xs opacity-80">{opt.hint}</div>
                </div>
              </button>
            );
          })}
        </div>

        <div>
          <label className="block text-xs font-semibold text-slate-700">
            Decision Reason / Staff Note {choice === "decline" && <span className="text-rose-600">* (Required)</span>}
          </label>
          <textarea
            rows={3}
            value={reason}
            onChange={(e) => setReason(e.target.value)}
            placeholder={
              choice === "decline"
                ? "Explain clearly why the application is declined..."
                : "Optional notes (e.g. slot confirmed, follow-up question sent)..."
            }
            className="mt-1 w-full rounded-lg border border-slate-300 px-3 py-2 text-sm focus:border-slate-900 focus:outline-none"
          />
        </div>

        {error && (
          <div className="rounded-lg border border-rose-200 bg-rose-50 px-3 py-2 text-xs font-medium text-rose-800">
            {error}
          </div>
        )}
        {savedNotice && (
          <div className="flex items-center gap-1.5 rounded-lg border border-emerald-200 bg-emerald-50 px-3 py-2 text-xs font-medium text-emerald-800">
            <Check className="h-4 w-4" /> Decision recorded separately from draft and logged in history.
          </div>
        )}

        <button
          type="submit"
          disabled={saving}
          className="w-full rounded-lg bg-slate-900 px-4 py-2.5 text-sm font-semibold text-white transition hover:bg-slate-800 disabled:opacity-50 cursor-pointer"
        >
          {saving ? "Saving..." : currentDecision ? "Update Staff Decision" : "Record Staff Decision"}
        </button>
      </form>

      <div className="border-t border-slate-200 bg-slate-50/70 px-5 py-4 rounded-b-[10px]">
        <div className="flex items-center gap-1.5 text-xs font-semibold text-slate-700">
          <History className="h-3.5 w-3.5 text-slate-500" />
          Decision Change History ({history.length})
        </div>
        {history.length === 0 ? (
          <p className="mt-2 text-xs text-slate-500">No decisions recorded yet for this application.</p>
        ) : (
          <ul className="mt-2.5 space-y-2">
            {history.map((entry) => (
              <li
                key={entry.id}
                className="rounded-lg border border-slate-200 bg-white px-3 py-2 text-xs"
              >
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span
                    className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${DECISION_BADGE[entry.decision].classes}`}
                  >
                    {DECISION_BADGE[entry.decision].label}
                  </span>
                  <span className="inline-flex items-center gap-1 text-[11px] text-slate-500">
                    <Clock className="h-3 w-3" />
                    {entry.changed_at} • {entry.reviewer}
                  </span>
                </div>
                {entry.reason && <p className="mt-1 text-slate-700">{entry.reason}</p>}
              </li>
            ))}
          </ul>
        )}
      </div>
    </section>
  );
}
