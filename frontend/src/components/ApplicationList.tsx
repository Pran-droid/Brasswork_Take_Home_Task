import { AlertOctagon, Search } from "lucide-react";
import type { ApplicationSummary, FilterState } from "../types/models";
import { DECISION_BADGE } from "./DecisionPanel";

interface Props {
  items: ApplicationSummary[];
  selectedId: string | null;
  filters: FilterState;
  allowedTags: string[];
  areas: string[];
  onFilterChange: (next: FilterState) => void;
  onSelect: (applicationId: string) => void;
}

export function ApplicationList({
  items,
  selectedId,
  filters,
  allowedTags,
  areas,
  onFilterChange,
  onSelect,
}: Props) {
  const update = (patch: Partial<FilterState>) => onFilterChange({ ...filters, ...patch });

  return (
    <aside className="flex h-full flex-col border-r border-slate-200 bg-white">
      <div className="space-y-2.5 border-b border-slate-200 p-4">
        <div className="relative">
          <Search className="pointer-events-none absolute left-3 top-2.5 h-4 w-4 text-slate-400" />
          <input
            type="text"
            value={filters.search}
            onChange={(e) => update({ search: e.target.value })}
            placeholder="Search name, APP-ID, keywords..."
            className="w-full rounded-lg border border-slate-300 py-1.5 pl-9 pr-3 text-xs focus:border-slate-900 focus:outline-none"
          />
        </div>

        <div className="grid grid-cols-2 gap-2">
          <select
            value={filters.area}
            onChange={(e) => update({ area: e.target.value })}
            aria-label="Filter by area"
            className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs focus:border-slate-900 focus:outline-none"
          >
            <option value="">All Areas</option>
            {areas.map((a) => (
              <option key={a} value={a}>
                {a}
              </option>
            ))}
            <option value="ROBOTICS">ROBOTICS (Unknown)</option>
          </select>

          <select
            value={filters.decision_status}
            onChange={(e) => update({ decision_status: e.target.value })}
            aria-label="Filter by decision"
            className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs focus:border-slate-900 focus:outline-none"
          >
            <option value="">All Decisions</option>
            <option value="pending">Pending</option>
            <option value="book_induction">Book Induction</option>
            <option value="ask_more_info">Ask More Info</option>
            <option value="decline">Declined</option>
          </select>

          <select
            value={filters.rule_status}
            onChange={(e) => update({ rule_status: e.target.value })}
            aria-label="Filter by rule check status"
            className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs focus:border-slate-900 focus:outline-none"
          >
            <option value="">All Rule States</option>
            <option value="ready">Eligible (no blockers)</option>
            <option value="blocking">Has Blocking / Unclear</option>
            <option value="has_unclear">Has Unclear</option>
            <option value="has_fail">Any Fail (incl. induction)</option>
          </select>

          <select
            value={filters.needs_review}
            onChange={(e) => update({ needs_review: e.target.value })}
            aria-label="Filter by review flag"
            className="rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs focus:border-slate-900 focus:outline-none"
          >
            <option value="">All Review Flags</option>
            <option value="true">Needs Review</option>
            <option value="false">No Flag</option>
          </select>
        </div>

        <div className="flex items-center gap-2">
          <select
            value={filters.tag}
            onChange={(e) => update({ tag: e.target.value })}
            aria-label="Filter by tag"
            className="w-full rounded-lg border border-slate-300 bg-white px-2 py-1.5 text-xs focus:border-slate-900 focus:outline-none"
          >
            <option value="">All Draft Tags</option>
            {allowedTags.map((t) => (
              <option key={t} value={t}>
                Tag: {t}
              </option>
            ))}
          </select>
          {(filters.search ||
            filters.area ||
            filters.rule_status ||
            filters.needs_review ||
            filters.decision_status ||
            filters.tag) && (
            <button
              type="button"
              onClick={() =>
                onFilterChange({
                  search: "",
                  area: "",
                  rule_status: "",
                  needs_review: "",
                  decision_status: "",
                  tag: "",
                })
              }
              className="shrink-0 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-600 hover:bg-slate-100 cursor-pointer"
            >
              Reset
            </button>
          )}
        </div>

        <div className="text-[11px] font-medium text-slate-500">Showing {items.length} applications</div>
      </div>

      <div className="flex-1 overflow-y-auto divide-y divide-slate-100">
        {items.length === 0 ? (
          <div className="p-6 text-center text-xs text-slate-500">No applications match the current filters.</div>
        ) : (
          items.map((item) => {
            const active = item.application_id === selectedId;
            return (
              <button
                key={item.application_id}
                type="button"
                onClick={() => onSelect(item.application_id)}
                className={`w-full px-4 py-3 text-left transition cursor-pointer ${
                  active ? "bg-slate-900 text-white" : "hover:bg-slate-50"
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="truncate text-sm font-semibold">{item.applicant_name}</span>
                  <span
                    className={`shrink-0 font-mono text-[11px] ${
                      active ? "text-slate-300" : "text-slate-500"
                    }`}
                  >
                    {item.application_id}
                  </span>
                </div>

                <div className="mt-1.5 flex flex-wrap items-center gap-1.5">
                  {item.requested_areas.map((a) => (
                    <span
                      key={a}
                      className={`rounded px-1.5 py-0.5 font-mono text-[10px] font-semibold ${
                        active ? "bg-slate-700 text-slate-100" : "bg-slate-100 text-slate-700"
                      }`}
                    >
                      {a}
                    </span>
                  ))}

                  {item.needs_review && (
                    <span
                      className={`inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 text-[10px] font-semibold ${
                        active ? "bg-amber-400 text-amber-950" : "bg-amber-100 text-amber-900"
                      }`}
                    >
                      <AlertOctagon className="h-2.5 w-2.5" />
                      Review
                    </span>
                  )}

                  {item.decision ? (
                    <span
                      className={`rounded border px-1.5 py-0.5 text-[10px] font-semibold ${
                        DECISION_BADGE[item.decision].classes
                      }`}
                    >
                      {DECISION_BADGE[item.decision].label}
                    </span>
                  ) : (
                    <span
                      className={`rounded px-1.5 py-0.5 text-[10px] ${
                        active ? "bg-slate-800 text-slate-300" : "bg-slate-100 text-slate-500"
                      }`}
                    >
                      Pending
                    </span>
                  )}
                </div>
              </button>
            );
          })
        )}
      </div>
    </aside>
  );
}
