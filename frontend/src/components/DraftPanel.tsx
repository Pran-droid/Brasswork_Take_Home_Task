import { AlertOctagon, Bot, Quote, Sparkles } from "lucide-react";
import type { DraftData } from "../types/models";

interface Props {
  draft: DraftData | null;
}

export function DraftPanel({ draft }: Props) {
  if (!draft) {
    return (
      <section className="rounded-xl border border-dashed border-indigo-200 bg-indigo-50/40 p-5 text-sm text-indigo-800">
        No AI draft was generated for this application.
      </section>
    );
  }

  return (
    <section className="rounded-xl border-2 border-indigo-200 bg-gradient-to-b from-indigo-50/70 to-white shadow-sm">
      <div className="flex flex-wrap items-center justify-between gap-2 border-b border-indigo-100 bg-indigo-50/90 px-5 py-3">
        <div className="flex items-center gap-2">
          <Bot className="h-4 w-4 text-indigo-700" />
          <h3 className="text-sm font-semibold text-indigo-950">Model Draft Note</h3>
        </div>
        <div className="flex flex-wrap items-center gap-2">
          <span className="rounded-full bg-indigo-700 px-2.5 py-0.5 text-[11px] font-bold tracking-wide text-white uppercase">
            DRAFT ONLY • NOT A DECISION
          </span>
          <span className="rounded-full border border-indigo-200 bg-white px-2.5 py-0.5 font-mono text-[11px] text-indigo-700">
            {draft.drafted_by}
            {draft.model ? ` (${draft.model})` : ""}
          </span>
        </div>
      </div>

      <div className="space-y-4 p-5">
        {draft.needs_review && (
          <div className="rounded-lg border border-amber-300 bg-amber-50 p-3.5">
            <div className="flex items-center gap-2 text-xs font-semibold text-amber-900">
              <AlertOctagon className="h-4 w-4 shrink-0 text-amber-700" />
              Flagged for Careful Human Review (`needs_review: true`)
            </div>
            {draft.review_reasons.length > 0 && (
              <ul className="mt-1.5 list-disc space-y-1 pl-5 text-xs text-amber-900">
                {draft.review_reasons.map((reason, i) => (
                  <li key={i}>{reason}</li>
                ))}
              </ul>
            )}
          </div>
        )}

        <div>
          <h4 className="text-xs font-semibold tracking-wide text-slate-500 uppercase">Draft Summary</h4>
          <p className="mt-1 text-sm leading-relaxed text-slate-800">{draft.summary}</p>
        </div>

        <div>
          <h4 className="text-xs font-semibold tracking-wide text-slate-500 uppercase">Suggested Tags</h4>
          <div className="mt-1.5 flex flex-wrap gap-1.5">
            {draft.tags.length === 0 ? (
              <span className="text-xs italic text-slate-400">No tags inferred</span>
            ) : (
              draft.tags.map((tag) => (
                <span
                  key={tag}
                  className="inline-flex items-center gap-1 rounded-md border border-indigo-200 bg-indigo-50 px-2 py-0.5 text-xs font-medium text-indigo-900"
                >
                  <Sparkles className="h-3 w-3 text-indigo-500" />
                  {tag}
                </span>
              ))
            )}
          </div>
        </div>

        {draft.suggested_areas.length > 0 && (
          <div>
            <h4 className="text-xs font-semibold tracking-wide text-slate-500 uppercase">Suggested Areas (Draft)</h4>
            <ul className="mt-1.5 space-y-1.5">
              {draft.suggested_areas.map((sa, idx) => (
                <li
                  key={`${sa.area_id}-${idx}`}
                  className="flex items-start gap-2 rounded-lg border border-slate-100 bg-white px-3 py-2 text-xs"
                >
                  <span className="rounded bg-slate-100 px-1.5 py-0.5 font-mono font-semibold text-slate-800">
                    {sa.area_id}
                  </span>
                  <span className="text-slate-700">{sa.reason}</span>
                </li>
              ))}
            </ul>
          </div>
        )}

        {draft.evidence.length > 0 && (
          <div>
            <h4 className="text-xs font-semibold tracking-wide text-slate-500 uppercase">Verbatim Evidence</h4>
            <div className="mt-1.5 space-y-2">
              {draft.evidence.map((ev, idx) => (
                <div
                  key={idx}
                  className="rounded-lg border border-slate-200 bg-slate-50/80 px-3 py-2 text-xs text-slate-700"
                >
                  <span className="mb-1 inline-block rounded bg-slate-200 px-1.5 py-0.5 font-mono text-[10px] font-semibold text-slate-700">
                    {ev.field}
                  </span>
                  <div className="flex items-start gap-1.5 italic text-slate-700">
                    <Quote className="mt-0.5 h-3 w-3 shrink-0 text-slate-400" />
                    <span>{ev.quote}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        )}

        {draft.questions_for_staff.length > 0 && (
          <div>
            <h4 className="text-xs font-semibold tracking-wide text-slate-500 uppercase">Questions for Staff</h4>
            <ul className="mt-1.5 list-disc space-y-1 pl-5 text-xs text-slate-700">
              {draft.questions_for_staff.map((q, idx) => (
                <li key={idx}>{q}</li>
              ))}
            </ul>
          </div>
        )}
      </div>
    </section>
  );
}
