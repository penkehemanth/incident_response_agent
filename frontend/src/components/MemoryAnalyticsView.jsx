import React, { useState } from "react";
import { BarChart3, Brain, RefreshCw, Search, Sparkles } from "lucide-react";

export default function MemoryAnalyticsView({
  memoryStatus,
  memoryData,
  analytics,
  onRecall,
  onReflect,
  onSyncPending,
  onInitBank,
  busyAction,
}) {
  const [query, setQuery] = useState("Payment API HTTP 503 connection pool exhausted");
  const [serviceFilter, setServiceFilter] = useState("Payment API");
  const [recallOut, setRecallOut] = useState(null);
  const [reflectOut, setReflectOut] = useState(null);

  const hs = memoryStatus?.hindsight || {};
  const records = memoryData?.records || [];
  const liveMemories = memoryData?.live_hindsight_memories || [];

  const handleRecall = async (e) => {
    e.preventDefault();
    const res = await onRecall({ query, service: serviceFilter || null, budget: "high" });
    setRecallOut(res);
  };

  const handleReflect = async () => {
    const res = await onReflect({ query, service: serviceFilter || null, budget: "low" });
    setReflectOut(res);
  };

  return (
    <div className="space-y-6">
      {/* Hindsight Connection Status Banner */}
      <div className="rounded-xl border border-cyan-200 bg-cyan-50/40 p-5 shadow-sm dark:shadow-none dark:border-cyan-500/30 dark:bg-[#0c1629]">
        <div className="flex flex-col gap-4 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <Brain className="h-5 w-5 text-cyan-600 dark:text-cyan-400" />
              <h2 className="text-lg font-bold text-slate-900 dark:text-white">Hindsight Persistent Memory Bank</h2>
              <span
                className={`rounded-full border px-2.5 py-0.5 text-xs font-semibold ${
                  hs.connected
                    ? "border-emerald-200 bg-emerald-50 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300 dark:border-emerald-500/40"
                    : "border-amber-200 bg-amber-50 text-amber-800 dark:bg-amber-500/20 dark:text-amber-300 dark:border-amber-500/40"
                }`}
              >
                {hs.connected ? `Connected (${hs.mode})` : hs.mode || "unconfigured"}
              </span>
            </div>
            <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
              Endpoint: <code className="font-semibold text-slate-800 dark:text-slate-200">{hs.base_url}</code> · Bank ID:{" "}
              <code className="font-semibold text-cyan-700 dark:text-cyan-300">{hs.bank_id}</code> · {hs.message}
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              onClick={onInitBank}
              disabled={!!busyAction}
              className="rounded-lg border border-cyan-300 bg-white px-3 py-2 text-xs font-semibold text-cyan-700 hover:bg-cyan-50 disabled:opacity-50 dark:border-cyan-500/40 dark:bg-cyan-500/15 dark:text-cyan-200 dark:hover:bg-cyan-500/25"
            >
              Initialize SRE Bank
            </button>
            <button
              onClick={onSyncPending}
              disabled={!!busyAction}
              className="inline-flex items-center gap-1.5 rounded-lg bg-teal-600 px-3 py-2 text-xs font-semibold text-white hover:bg-teal-500 disabled:opacity-50"
            >
              <RefreshCw className="h-3.5 w-3.5" />
              Sync Pending Memories ({memoryStatus?.telemetry?.pending_sync ?? 0})
            </button>
          </div>
        </div>
      </div>

      {/* Live Recall & Reflect Sandbox */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-4 shadow-sm dark:shadow-none dark:border-slate-800 dark:bg-[#0d1424]">
        <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900 dark:text-white">
          <Search className="h-4 w-4 text-cyan-600 dark:text-cyan-400" />
          Live Hindsight Recall & Reflect Tester
        </h3>
        <form onSubmit={handleRecall} className="grid grid-cols-1 gap-3 md:grid-cols-4">
          <input
            type="text"
            aria-label="Hindsight recall query"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Describe symptoms or error message..."
            className="md:col-span-2 rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-cyan-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-white"
          />
          <input
            type="text"
            aria-label="Service filter"
            value={serviceFilter}
            onChange={(e) => setServiceFilter(e.target.value)}
            placeholder="Service (optional)"
            className="rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 focus:border-cyan-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-white"
          />
          <div className="flex gap-2">
            <button
              type="submit"
              disabled={!!busyAction}
              className="flex-1 rounded-lg bg-cyan-600 px-3 py-2 text-xs font-semibold text-white hover:bg-cyan-500"
            >
              Recall
            </button>
            <button
              type="button"
              onClick={handleReflect}
              disabled={!!busyAction}
              className="flex-1 inline-flex items-center justify-center gap-1 rounded-lg bg-indigo-600 px-3 py-2 text-xs font-semibold text-white hover:bg-indigo-500"
            >
              <Sparkles className="h-3.5 w-3.5" />
              Reflect
            </button>
          </div>
        </form>

        {recallOut && (
          <div className="rounded-lg border border-slate-200 bg-slate-50 p-4 text-xs space-y-2 dark:border-slate-800 dark:bg-slate-950/70">
            <div className="font-semibold text-cyan-700 dark:text-cyan-300">
              Recall Status: {recallOut.status} ({recallOut.matches?.length || 0} matches)
            </div>
            {recallOut.error && <div className="text-amber-700 dark:text-amber-300">{recallOut.error}</div>}
            {recallOut.matches?.map((m, i) => (
              <div
                key={i}
                className="rounded border border-slate-200 bg-white p-2.5 dark:border-slate-800 dark:bg-slate-900"
              >
                <span className="font-mono font-bold text-teal-700 dark:text-teal-300">
                  {m.source_incident_id || "Memory"}
                </span>
                {m.runbook_id && (
                  <span className="ml-2 text-slate-600 dark:text-slate-400">Runbook: {m.runbook_id}</span>
                )}
                <p className="mt-1 text-slate-700 dark:text-slate-300 whitespace-pre-wrap">{m.text}</p>
              </div>
            ))}
          </div>
        )}

        {reflectOut && (
          <div className="rounded-lg border border-indigo-200 bg-indigo-50/70 p-4 text-xs dark:border-indigo-500/30 dark:bg-indigo-950/20">
            <div className="font-semibold text-indigo-800 dark:text-indigo-300 mb-1">
              Hindsight Reflect ({reflectOut.status})
            </div>
            {reflectOut.error && <div className="text-amber-700 dark:text-amber-300">{reflectOut.error}</div>}
            <p className="text-slate-800 dark:text-slate-200 whitespace-pre-wrap">
              {reflectOut.summary || "No synthesis returned."}
            </p>
          </div>
        )}
      </div>

      {/* Learning Analytics Charts */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-2">
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:shadow-none dark:border-slate-800 dark:bg-[#0d1424]">
          <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900 dark:text-white mb-4">
            <BarChart3 className="h-4 w-4 text-cyan-600 dark:text-cyan-400" />
            Incidents by Service
          </h3>
          {!analytics?.by_service?.length ? (
            <p className="text-sm text-slate-600 dark:text-slate-400">No incident data yet.</p>
          ) : (
            <div className="space-y-3">
              {analytics.by_service.map((row) => {
                const maxVal = Math.max(...analytics.by_service.map((r) => r.count), 1);
                const pct = Math.round((row.count / maxVal) * 100);
                return (
                  <div key={row.service} className="text-xs">
                    <div className="flex justify-between text-slate-700 dark:text-slate-300 mb-1">
                      <span>{row.service}</span>
                      <span className="font-mono font-semibold">{row.count}</span>
                    </div>
                    <div className="h-2 rounded-full bg-slate-200 dark:bg-slate-800 overflow-hidden">
                      <div className="h-full rounded-full bg-cyan-600 dark:bg-cyan-500" style={{ width: `${pct}%` }} />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:shadow-none dark:border-slate-800 dark:bg-[#0d1424]">
          <h3 className="text-base font-semibold text-slate-900 dark:text-white mb-4">Runbook Effectiveness</h3>
          {!analytics?.runbook_effectiveness?.length ? (
            <p className="text-sm text-slate-600 dark:text-slate-400">
              Complete post-mortems to measure runbook recovery rates.
            </p>
          ) : (
            <div className="space-y-2.5 text-xs">
              {analytics.runbook_effectiveness.map((rb) => (
                <div
                  key={rb.runbook}
                  className="flex items-center justify-between rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-900/60"
                >
                  <span className="font-mono font-bold text-teal-700 dark:text-teal-300">{rb.runbook}</span>
                  <div className="flex items-center gap-3 text-slate-700 dark:text-slate-300">
                    <span className="font-medium text-emerald-700 dark:text-emerald-300">{rb.successes} resolved</span>
                    {rb.failures > 0 && (
                      <span className="font-medium text-rose-700 dark:text-rose-300">{rb.failures} failed</span>
                    )}
                    <span>{rb.avg_recovery_minutes ?? "—"}m avg MTTR</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>

      {/* Retained Memory Registry */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:shadow-none dark:border-slate-800 dark:bg-[#0d1424]">
        <h3 className="text-base font-semibold text-slate-900 dark:text-white mb-3">
          Verified Operational Memories & Recall Hits
        </h3>
        {records.length === 0 ? (
          <p className="text-sm text-slate-600 dark:text-slate-400">No verified memories recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-600 dark:border-slate-800 dark:text-slate-400">
                <tr>
                  <th className="py-2 pr-3">Incident</th>
                  <th className="py-2 pr-3">Service</th>
                  <th className="py-2 pr-3">Verified Root Cause</th>
                  <th className="py-2 pr-3">Runbook</th>
                  <th className="py-2 pr-3">Recall Hits</th>
                  <th className="py-2 pr-3">Hindsight Status</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800/70">
                {records.map((rec) => (
                  <tr key={rec.incident_id}>
                    <td className="py-2.5 pr-3 font-mono font-bold text-cyan-700 dark:text-cyan-300">
                      {rec.incident_id}
                    </td>
                    <td className="py-2.5 pr-3 text-slate-800 dark:text-slate-200">{rec.service}</td>
                    <td className="py-2.5 pr-3 text-slate-600 dark:text-slate-300 max-w-md">{rec.root_cause}</td>
                    <td className="py-2.5 pr-3 font-mono text-teal-700 dark:text-teal-300">{rec.runbook_id}</td>
                    <td className="py-2.5 pr-3 font-mono font-semibold text-slate-900 dark:text-white">
                      {rec.recall_count}
                    </td>
                    <td className="py-2.5 pr-3">
                      <span
                        className={`rounded px-2 py-0.5 text-[11px] font-medium border ${
                          rec.retention_mode === "pending_sync"
                            ? "border-amber-200 bg-amber-50 text-amber-800 dark:border-transparent dark:bg-amber-500/20 dark:text-amber-200"
                            : "border-teal-200 bg-teal-50 text-teal-800 dark:border-transparent dark:bg-teal-500/20 dark:text-teal-200"
                        }`}
                      >
                        {rec.retention_mode}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}

        {liveMemories.length > 0 && (
          <div className="mt-5 border-t border-slate-200 pt-4 dark:border-slate-800">
            <h4 className="text-xs font-semibold uppercase tracking-wider text-cyan-700 dark:text-cyan-300 mb-2">
              Live Hindsight Cloud Memory Units ({liveMemories.length})
            </h4>
            <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
              {liveMemories.slice(0, 8).map((lm) => (
                <div
                  key={lm.id}
                  className="rounded border border-slate-200 bg-slate-50 p-2.5 text-xs dark:border-slate-800 dark:bg-slate-950"
                >
                  <div className="flex justify-between text-[11px] text-slate-500 dark:text-slate-400">
                    <span>{lm.type}</span>
                    <span className="font-mono">{lm.document_id}</span>
                  </div>
                  <p className="mt-1 text-slate-800 dark:text-slate-200 line-clamp-3">{lm.text}</p>
                </div>
              ))}
            </div>
          </div>
        )}
      </div>
    </div>
  );
}
