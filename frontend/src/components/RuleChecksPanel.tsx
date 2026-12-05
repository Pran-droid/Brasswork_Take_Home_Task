import { AlertTriangle, CheckCircle2, HelpCircle, ShieldCheck, XCircle } from "lucide-react";
import type { RuleCheck } from "../types/models";

interface Props {
  ruleChecks: RuleCheck[];
}

const RESULT_BADGE: Record<RuleCheck["result"], { bg: string; icon: typeof CheckCircle2; label: string }> = {
  pass: { bg: "bg-emerald-50 text-emerald-800 border-emerald-200", icon: CheckCircle2, label: "PASS" },
  fail: { bg: "bg-rose-50 text-rose-800 border-rose-200", icon: XCircle, label: "FAIL" },
  unclear: { bg: "bg-amber-50 text-amber-800 border-amber-200", icon: HelpCircle, label: "UNCLEAR" },
};

const CHECK_LABELS: Record<RuleCheck["check"], string> = {
  area_open: "Area Open",
  age: "Age & Guardian",
  induction: "Safety Induction",
  availability: "Availability Overlap",
};

export function RuleChecksPanel({ ruleChecks }: Props) {
  return (
    <section className="rounded-xl border border-slate-200 bg-white shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-slate-100 px-5 py-3.5">
        <div className="flex items-center gap-2">
          <ShieldCheck className="h-4 w-4 text-teal-700" />
          <h3 className="text-sm font-semibold text-slate-900">Deterministic Rule Checks</h3>
        </div>
        <span className="rounded-full bg-teal-50 px-2.5 py-0.5 text-[11px] font-medium text-teal-800 border border-teal-200">
          Computed by Code • Not AI
        </span>
      </div>

      <div className="divide-y divide-slate-100">
        {ruleChecks.length === 0 ? (
          <div className="p-5 text-sm text-slate-500">No rule checks recorded.</div>
        ) : (
          ruleChecks.map((rc, idx) => {
            const meta = RESULT_BADGE[rc.result];
            const Icon = meta.icon;
            const needsIndNote = rc.check === "induction" && rc.result === "fail";
            return (
              <div key={`${rc.area_id}-${rc.check}-${idx}`} className="flex items-start justify-between gap-4 px-5 py-3">
                <div className="min-w-0">
                  <div className="flex flex-wrap items-center gap-2">
                    <span className="rounded bg-slate-100 px-2 py-0.5 font-mono text-xs font-semibold text-slate-800">
                      {rc.area_id}
                    </span>
                    <span className="text-xs font-semibold text-slate-700">{CHECK_LABELS[rc.check]}</span>
                    {needsIndNote && (
                      <span className="inline-flex items-center gap-1 rounded bg-sky-50 px-2 py-0.5 text-[11px] font-medium text-sky-800">
                        <AlertTriangle className="h-3 w-3" /> Needs booking
                      </span>
                    )}
                  </div>
                  <p className="mt-1 text-xs leading-relaxed text-slate-600">{rc.detail}</p>
                </div>
                <span
                  className={`inline-flex shrink-0 items-center gap-1 rounded-full border px-2.5 py-0.5 text-[11px] font-semibold ${meta.bg}`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {meta.label}
                </span>
              </div>
            );
          })
        )}
      </div>
    </section>
  );
}
