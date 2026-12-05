import { useCallback, useEffect, useState } from "react";
import { Download, FileWarning, Hammer, X } from "lucide-react";
import {
  fetchApplicationDetail,
  fetchApplications,
  fetchMeta,
  saveStaffDecision,
} from "./api/client";
import { ApplicationDetail } from "./components/ApplicationDetail";
import { ApplicationList } from "./components/ApplicationList";
import type {
  ApplicationDetailResponse,
  ApplicationSummary,
  DashboardStats,
  DecisionChoice,
  FilterState,
  MetaResponse,
} from "./types/models";

const INITIAL_FILTERS: FilterState = {
  search: "",
  area: "",
  rule_status: "",
  needs_review: "",
  decision_status: "",
  tag: "",
};

export function App() {
  const [meta, setMeta] = useState<MetaResponse | null>(null);
  const [items, setItems] = useState<ApplicationSummary[]>([]);
  const [stats, setStats] = useState<DashboardStats>({
    total: 0,
    pending: 0,
    book_induction: 0,
    ask_more_info: 0,
    decline: 0,
    needs_review: 0,
    rejected: 0,
    superseded: 0,
  });
  const [filters, setFilters] = useState<FilterState>(INITIAL_FILTERS);
  const [selectedId, setSelectedId] = useState<string | null>(null);
  const [detail, setDetail] = useState<ApplicationDetailResponse | null>(null);
  const [loadingDetail, setLoadingDetail] = useState(false);
  const [showAuditModal, setShowAuditModal] = useState(false);
  const [errorBanner, setErrorBanner] = useState<string | null>(null);

  useEffect(() => {
    fetchMeta()
      .then(setMeta)
      .catch((err) => setErrorBanner(err instanceof Error ? err.message : "Failed to load metadata"));
  }, []);

  const refreshList = useCallback(
    async (activeFilters: FilterState, preserveSelection = true) => {
      try {
        const res = await fetchApplications(activeFilters);
        setItems(res.items);
        setStats(res.stats);
        setSelectedId((prev) => {
          if (preserveSelection && prev && res.items.some((i) => i.application_id === prev)) {
            return prev;
          }
          return res.items[0]?.application_id ?? null;
        });
      } catch (err) {
        setErrorBanner(err instanceof Error ? err.message : "Failed to fetch applications");
      }
    },
    [],
  );

  useEffect(() => {
    void refreshList(filters);
  }, [filters, refreshList]);

  useEffect(() => {
    if (!selectedId) {
      setDetail(null);
      return;
    }
    setLoadingDetail(true);
    fetchApplicationDetail(selectedId)
      .then((d) => {
        setDetail(d);
        setErrorBanner(null);
      })
      .catch((err) => setErrorBanner(err instanceof Error ? err.message : "Failed to load details"))
      .finally(() => setLoadingDetail(false));
  }, [selectedId]);

  async function handleSaveDecision(
    applicationId: string,
    payload: { decision: DecisionChoice; reason: string; reviewer: string },
  ) {
    const updated = await saveStaffDecision(applicationId, payload);
    setDetail(updated);
    await refreshList(filters, true);
  }

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-slate-50">
      {/* Top Navbar */}
      <header className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-200 bg-white px-5 py-3 shadow-xs">
        <div className="flex items-center gap-3">
          <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-slate-900 text-white">
            <Hammer className="h-5 w-5" />
          </div>
          <div>
            <h1 className="text-base font-bold text-slate-900">Brasswork Makerspace Reviewer</h1>
            <p className="text-xs text-slate-500">
              AI drafts, a person decides • Rules evaluated as of {meta?.as_of || "2026-12-01"}
            </p>
          </div>
        </div>

        <div className="flex flex-wrap items-center gap-2 text-xs">
          <span className="rounded-md bg-slate-100 px-2.5 py-1 font-medium text-slate-700">
            Current: <strong>{stats.total}</strong>
          </span>
          <span className="rounded-md bg-amber-50 px-2.5 py-1 font-medium text-amber-800 border border-amber-200">
            Needs Review: <strong>{stats.needs_review}</strong>
          </span>
          <span className="rounded-md bg-slate-100 px-2.5 py-1 font-medium text-slate-700">
            Pending: <strong>{stats.pending}</strong>
          </span>
          <span className="rounded-md bg-emerald-50 px-2.5 py-1 font-medium text-emerald-800 border border-emerald-200">
            Booked: <strong>{stats.book_induction}</strong>
          </span>
          <span className="rounded-md bg-sky-50 px-2.5 py-1 font-medium text-sky-800 border border-sky-200">
            More Info: <strong>{stats.ask_more_info}</strong>
          </span>
          <span className="rounded-md bg-rose-50 px-2.5 py-1 font-medium text-rose-800 border border-rose-200">
            Declined: <strong>{stats.decline}</strong>
          </span>

          <button
            type="button"
            onClick={() => setShowAuditModal(true)}
            className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 cursor-pointer"
          >
            <FileWarning className="h-3.5 w-3.5 text-slate-500" />
            Rejected ({stats.rejected}) / Superseded ({stats.superseded})
          </button>

          <a
            href="/api/export/decisions.csv"
            download="decisions.csv"
            className="inline-flex items-center gap-1.5 rounded-lg bg-slate-900 px-3 py-1.5 text-xs font-semibold text-white hover:bg-slate-800"
          >
            <Download className="h-3.5 w-3.5" />
            Export decisions.csv
          </a>
        </div>
      </header>

      {errorBanner && (
        <div className="border-b border-rose-200 bg-rose-50 px-5 py-2 text-xs font-medium text-rose-800">
          {errorBanner}
        </div>
      )}

      {/* Main Split Workspace */}
      <main className="grid min-h-0 flex-1 grid-cols-1 lg:grid-cols-12">
        <div className="min-h-0 lg:col-span-4 xl:col-span-3">
          <ApplicationList
            items={items}
            selectedId={selectedId}
            filters={filters}
            allowedTags={meta?.allowed_tags || []}
            areas={Object.keys(meta?.areas || {})}
            onFilterChange={setFilters}
            onSelect={setSelectedId}
          />
        </div>

        <div className="min-h-0 overflow-y-auto lg:col-span-8 xl:col-span-9">
          <ApplicationDetail
            detail={detail}
            loading={loadingDetail}
            asOfDate={meta?.as_of || "2026-12-01"}
            onSaveDecision={handleSaveDecision}
          />
        </div>
      </main>

      {/* Rejected & Superseded Modal */}
      {showAuditModal && meta && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-slate-900/50 p-4">
          <div className="max-h-[85vh] w-full max-w-3xl overflow-hidden rounded-xl bg-white shadow-xl flex flex-col">
            <div className="flex items-center justify-between border-b border-slate-200 px-5 py-3.5">
              <h2 className="text-sm font-bold text-slate-900">
                Pipeline Audit: Rejected ({meta.rejected.length}) & Superseded ({meta.superseded.length})
              </h2>
              <button
                type="button"
                onClick={() => setShowAuditModal(false)}
                className="rounded p-1 text-slate-500 hover:bg-slate-100 cursor-pointer"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <div className="overflow-y-auto p-5 space-y-5 text-xs">
              <div>
                <h3 className="font-semibold text-slate-800 mb-2">Rejected Lines (rejected.csv)</h3>
                <table className="w-full border border-slate-200">
                  <thead className="bg-slate-50 text-left">
                    <tr>
                      <th className="p-2 border-b border-slate-200">Line</th>
                      <th className="p-2 border-b border-slate-200">Application ID</th>
                      <th className="p-2 border-b border-slate-200">Reason</th>
                    </tr>
                  </thead>
                  <tbody>
                    {meta.rejected.map((r, i) => (
                      <tr key={i} className="border-b border-slate-100">
                        <td className="p-2 font-mono">{r.line_number}</td>
                        <td className="p-2 font-mono">{r.application_id || "(none)"}</td>
                        <td className="p-2">{r.reason}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>

              <div>
                <h3 className="font-semibold text-slate-800 mb-2">Superseded Submissions (superseded.csv)</h3>
                <table className="w-full border border-slate-200">
                  <thead className="bg-slate-50 text-left">
                    <tr>
                      <th className="p-2 border-b border-slate-200">Earlier Application</th>
                      <th className="p-2 border-b border-slate-200">Replaced By (Latest)</th>
                    </tr>
                  </thead>
                  <tbody>
                    {meta.superseded.map((s, i) => (
                      <tr key={i} className="border-b border-slate-100">
                        <td className="p-2 font-mono">{s.application_id}</td>
                        <td className="p-2 font-mono">{s.replaced_by}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  );
}

export default App;
