import React, { useState } from "react";
import {
  Activity,
  AlertTriangle,
  Brain,
  CheckCircle2,
  Globe,
  Plus,
  RefreshCw,
  RotateCcw,
  ShieldAlert,
  Trash2,
  Zap,
} from "lucide-react";
import { EmptyState, SeverityBadge, StatusBadge } from "./Badges";

export default function OverviewView({
  analytics,
  incidents,
  targets,
  autoMonitor,
  onSelectIncident,
  onNavigate,
  onAddTarget,
  onDeleteTarget,
  onCheckAll,
  onCheckTarget,
  onToggleMonitor,
  onTriggerSampleFault,
  onResetWorkspace,
  busyAction,
}) {
  const kpis = analytics?.kpis || {};
  const [newTarget, setNewTarget] = useState({
    name: "",
    service: "",
    health_url: "",
    log_file_path: "",
  });

  const handleAdd = async (e) => {
    e.preventDefault();
    if (!newTarget.name.trim() || !newTarget.health_url.trim()) return;
    await onAddTarget({
      name: newTarget.name.trim(),
      service: newTarget.service.trim() || newTarget.name.trim(),
      environment: "production",
      health_url: newTarget.health_url.trim(),
      log_file_path: newTarget.log_file_path.trim() || null,
    });
    setNewTarget({ name: "", service: "", health_url: "", log_file_path: "" });
  };

  const cards = [
    {
      label: "Monitored Targets",
      value: `${kpis.targets_up ?? 0} UP / ${kpis.targets_down ?? 0} DOWN`,
      sub: autoMonitor ? "Live background monitor ON" : "Background monitor paused",
      icon: Globe,
      accent:
        "text-cyan-700 border-cyan-200 bg-cyan-50/70 dark:text-cyan-400 dark:border-cyan-500/20 dark:bg-cyan-500/5",
    },
    {
      label: "Active / Critical",
      value: `${kpis.active_incidents ?? 0}`,
      sub: `${kpis.critical_active ?? 0} Critical · ${kpis.pending_approvals ?? 0} awaiting approval`,
      icon: AlertTriangle,
      accent:
        "text-red-600 border-red-200 bg-red-50/70 dark:text-red-400 dark:border-red-500/20 dark:bg-red-500/5",
    },
    {
      label: "Resolved Incidents",
      value: `${kpis.resolved_incidents ?? 0}`,
      sub: kpis.avg_recovery_minutes ? `Avg MTTR ${kpis.avg_recovery_minutes}m` : "Awaiting resolutions",
      icon: CheckCircle2,
      accent:
        "text-emerald-600 border-emerald-200 bg-emerald-50/70 dark:text-emerald-400 dark:border-emerald-500/20 dark:bg-emerald-500/5",
    },
    {
      label: "Hindsight Memories",
      value: `${kpis.retained_in_hindsight ?? 0}`,
      sub: `${kpis.total_recall_hits ?? 0} recall hits · ${kpis.memory_assisted_investigations ?? 0} memory-assisted`,
      icon: Brain,
      accent:
        "text-indigo-700 border-indigo-200 bg-indigo-50/70 dark:text-indigo-300 dark:border-indigo-500/20 dark:bg-indigo-500/5",
    },
  ];

  const inputCls =
    "rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-900 placeholder:text-slate-400 focus:border-cyan-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-white";

  return (
    <div className="space-y-6">
      {/* KPI Row */}
      <div className="grid grid-cols-1 gap-4 sm:grid-cols-2 xl:grid-cols-4">
        {cards.map((c) => {
          const Icon = c.icon;
          return (
            <div key={c.label} className={`rounded-xl border p-4 shadow-sm dark:shadow-none ${c.accent}`}>
              <div className="flex items-center justify-between">
                <span className="text-xs font-medium uppercase tracking-wider text-slate-600 dark:text-slate-400">
                  {c.label}
                </span>
                <Icon className="h-4 w-4" />
              </div>
              <div className="mt-2 text-2xl font-bold text-slate-900 dark:text-white">{c.value}</div>
              <div className="mt-1 text-xs text-slate-600 dark:text-slate-400">{c.sub}</div>
            </div>
          );
        })}
      </div>

      {/* Live Website, API & Log Target Watcher */}
      <div className="rounded-xl border border-cyan-200 bg-white p-5 shadow-sm dark:shadow-none dark:border-cyan-500/30 dark:bg-[#0c1629] space-y-4">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="flex items-center gap-2 text-cyan-700 dark:text-cyan-300">
              <Globe className="h-4 w-4" />
              <span className="text-xs font-semibold uppercase tracking-wider">
                Live Website, API & Log File Monitor
              </span>
            </div>
            <h2 className="mt-1 text-lg font-semibold text-slate-900 dark:text-white">
              Real-Time Endpoint Health & Outage Detection
            </h2>
            <p className="text-xs text-slate-600 dark:text-slate-400">
              Monitors live HTTP URLs and local log files. Any HTTP 4xx/5xx, timeout, or connection refusal automatically opens and investigates an incident.
            </p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              onClick={() => onToggleMonitor(!autoMonitor)}
              disabled={!!busyAction}
              className={`rounded-lg border px-3 py-2 text-xs font-semibold ${
                autoMonitor
                  ? "border-emerald-300 bg-emerald-50 text-emerald-800 dark:border-emerald-500/40 dark:bg-emerald-500/15 dark:text-emerald-200"
                  : "border-slate-300 bg-slate-100 text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
              }`}
            >
              Auto-Monitor: {autoMonitor ? "ON" : "PAUSED"}
            </button>
            <button
              onClick={onCheckAll}
              disabled={!!busyAction}
              className="inline-flex items-center gap-1.5 rounded-lg bg-cyan-600 px-3 py-2 text-xs font-semibold text-white hover:bg-cyan-500 disabled:opacity-50"
            >
              <RefreshCw className={`h-3.5 w-3.5 ${busyAction === "check-all" ? "animate-spin" : ""}`} />
              Check All Targets Now
            </button>
            <button
              onClick={onResetWorkspace}
              disabled={!!busyAction}
              className="inline-flex items-center gap-1.5 rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              Clear Incidents
            </button>
          </div>
        </div>

        {/* Target Cards */}
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
          {targets.map((t) => (
            <div
              key={t.id}
              className="rounded-lg border border-slate-200 bg-slate-50/80 p-3.5 dark:border-slate-800 dark:bg-slate-950/70"
            >
              <div className="flex items-start justify-between gap-2">
                <div>
                  <div className="flex items-center gap-2">
                    <span className="font-mono text-xs font-bold text-cyan-700 dark:text-cyan-300">{t.id}</span>
                    <span className="text-sm font-semibold text-slate-900 dark:text-white">{t.name}</span>
                    <span
                      className={`rounded-full px-2 py-0.5 text-[10px] font-bold ${
                        t.last_status === "UP"
                          ? "bg-emerald-100 text-emerald-800 dark:bg-emerald-500/20 dark:text-emerald-300"
                          : t.last_status === "DOWN" || t.last_status === "DEGRADED"
                          ? "bg-red-100 text-red-800 dark:bg-red-500/20 dark:text-red-300"
                          : "bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
                      }`}
                    >
                      {t.last_status}
                    </span>
                  </div>
                  <div className="mt-1 font-mono text-[11px] text-slate-600 dark:text-slate-400 break-all">
                    {t.health_url}
                  </div>
                  {t.log_file_path && (
                    <div className="text-[11px] text-slate-500 dark:text-slate-400">
                      Watched log: <code>{t.log_file_path}</code>
                    </div>
                  )}
                </div>

                <div className="flex items-center gap-1.5">
                  <button
                    onClick={() => onCheckTarget(t.id)}
                    disabled={!!busyAction}
                    className="rounded border border-slate-300 bg-white px-2.5 py-1 text-[11px] font-medium text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200"
                  >
                    Probe
                  </button>
                  {t.id !== "TGT-001" && (
                    <button
                      onClick={() => onDeleteTarget(t.id)}
                      aria-label={`Delete target ${t.id}`}
                      className="rounded border border-rose-200 bg-rose-50 p-1 text-rose-700 hover:bg-rose-100 dark:border-rose-500/30 dark:bg-rose-500/10 dark:text-rose-300"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  )}
                </div>
              </div>

              <div className="mt-2 flex flex-wrap items-center gap-3 text-[11px] text-slate-600 dark:text-slate-400">
                <span>HTTP: <strong>{t.last_http_code ?? "—"}</strong></span>
                <span>Latency: <strong>{t.last_latency_ms != null ? `${t.last_latency_ms}ms` : "—"}</strong></span>
                {t.active_incident_id && (
                  <button
                    onClick={() => {
                      onSelectIncident(t.active_incident_id);
                      onNavigate("investigation");
                    }}
                    className="font-semibold text-amber-700 underline dark:text-amber-300"
                  >
                    Active: {t.active_incident_id}
                  </button>
                )}
                {t.last_error && <span className="text-rose-700 dark:text-rose-300 truncate max-w-xs">{t.last_error}</span>}
              </div>
            </div>
          ))}
        </div>

        {/* Built-in Live Microservice Fault Controls (Port 9001) */}
        <div className="rounded-lg border border-amber-200 bg-amber-50/70 p-3 dark:border-amber-500/30 dark:bg-amber-500/5">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex items-center gap-1.5 text-xs font-semibold text-amber-800 dark:text-amber-200">
              <Zap className="h-3.5 w-3.5" />
              Live Target Service Fault Injector (`http://127.0.0.1:9001`):
            </div>
            <div className="flex flex-wrap gap-1.5">
              {[
                ["db-pool-exhaust", "Break DB Pool (503)"],
                ["auth-expired", "Expire Auth Key (401)"],
                ["upstream-fail", "Break Upstream Gateway (503)"],
                ["memory-leak", "Trigger Memory Leak (503)"],
                ["recover-all", "Reset Target Healthy"],
              ].map(([key, label]) => (
                <button
                  key={key}
                  onClick={() => onTriggerSampleFault(key)}
                  disabled={!!busyAction}
                  className={`rounded px-2.5 py-1 text-[11px] font-semibold transition disabled:opacity-50 ${
                    key === "recover-all"
                      ? "bg-emerald-600 text-white hover:bg-emerald-500"
                      : "border border-amber-300 bg-white text-amber-900 hover:bg-amber-100 dark:border-amber-500/40 dark:bg-slate-900 dark:text-amber-200 dark:hover:bg-slate-800"
                  }`}
                >
                  {label}
                </button>
              ))}
            </div>
          </div>
        </div>

        {/* Add Custom Website / API Target */}
        <form onSubmit={handleAdd} className="grid grid-cols-1 gap-2 sm:grid-cols-5 pt-1">
          <input
            id="target-name"
            name="target_name"
            type="text"
            aria-label="Target Name"
            placeholder="Target Name (e.g. Prod API)"
            value={newTarget.name}
            onChange={(e) => setNewTarget({ ...newTarget, name: e.target.value })}
            className={inputCls}
            required
          />
          <input
            id="target-service"
            name="target_service"
            type="text"
            aria-label="Service Name"
            placeholder="Service (e.g. Billing API)"
            value={newTarget.service}
            onChange={(e) => setNewTarget({ ...newTarget, service: e.target.value })}
            className={inputCls}
          />
          <input
            id="target-health-url"
            name="target_health_url"
            type="url"
            aria-label="Health URL"
            placeholder="https://example.com/health"
            value={newTarget.health_url}
            onChange={(e) => setNewTarget({ ...newTarget, health_url: e.target.value })}
            className={`${inputCls} sm:col-span-2`}
            required
          />
          <button
            type="submit"
            disabled={!!busyAction}
            className="inline-flex items-center justify-center gap-1 rounded-lg bg-indigo-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-indigo-500 disabled:opacity-50"
          >
            <Plus className="h-3.5 w-3.5" />
            Add Live Site
          </button>
        </form>
      </div>

      {/* Active Queue + Recent Learnings */}
      <div className="grid grid-cols-1 gap-6 lg:grid-cols-3">
        <div className="lg:col-span-2 rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:shadow-none dark:border-slate-800 dark:bg-[#0d1424]">
          <div className="mb-4 flex items-center justify-between">
            <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900 dark:text-white">
              <Activity className="h-4 w-4 text-cyan-600 dark:text-cyan-400" />
              Detected Incidents Queue
            </h2>
            <button
              onClick={() => onNavigate("intake")}
              className="rounded-lg border border-cyan-200 bg-cyan-50 px-3 py-1.5 text-xs font-medium text-cyan-700 hover:bg-cyan-100 dark:border-transparent dark:bg-slate-800 dark:text-cyan-300"
            >
              + Upload Logs / Manual Intake
            </button>
          </div>

          {incidents.length === 0 ? (
            <EmptyState
              icon={ShieldAlert}
              title="All monitored systems healthy"
              description="Add any HTTP website/API above or trigger a fault on the Live Payment Gateway (port 9001) to watch IncidentIQ detect, diagnose, and heal it."
            />
          ) : (
            <div className="space-y-3">
              {incidents.map((inc) => (
                <div
                  key={inc.id}
                  onClick={() => {
                    onSelectIncident(inc.id);
                    onNavigate("investigation");
                  }}
                  className="cursor-pointer rounded-lg border border-slate-200 bg-slate-50/70 p-4 transition hover:border-cyan-500/60 hover:bg-white dark:border-slate-800 dark:bg-slate-900/60 dark:hover:border-cyan-500/50"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <div className="flex items-center gap-2">
                      <span className="font-mono text-xs font-bold text-cyan-700 dark:text-cyan-300">{inc.id}</span>
                      <span className="text-sm font-semibold text-slate-900 dark:text-white">{inc.title}</span>
                    </div>
                    <div className="flex items-center gap-2">
                      <SeverityBadge severity={inc.severity} />
                      <StatusBadge status={inc.status} />
                    </div>
                  </div>
                  <div className="mt-2 flex flex-wrap items-center gap-3 text-xs text-slate-600 dark:text-slate-400">
                    <span>Service: <strong className="text-slate-800 dark:text-slate-200">{inc.service}</strong></span>
                    <span>Category: <strong className="text-slate-800 dark:text-slate-200">{inc.category}</strong></span>
                    {inc.investigation_summary && (
                      <span className={inc.investigation_summary.memory_assisted ? "font-medium text-teal-700 dark:text-teal-300" : ""}>
                        {inc.investigation_summary.memory_assisted
                          ? `Hindsight Recall: ${inc.investigation_summary.historical_matches.join(", ")}`
                          : "No prior matching memory"}
                      </span>
                    )}
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>

        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:shadow-none dark:border-slate-800 dark:bg-[#0d1424]">
          <h2 className="flex items-center gap-2 text-base font-semibold text-slate-900 dark:text-white mb-4">
            <Brain className="h-4 w-4 text-teal-600 dark:text-teal-400" />
            Recent Verified Learnings
          </h2>
          {!analytics?.recent_learnings?.length ? (
            <p className="text-sm text-slate-600 dark:text-slate-400">
              Resolve an incident and submit its verified post-mortem to teach Hindsight.
            </p>
          ) : (
            <div className="space-y-3">
              {analytics.recent_learnings.map((item) => (
                <div key={item.incident_id} className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs dark:border-slate-800 dark:bg-slate-900/50">
                  <div className="flex items-center justify-between">
                    <span className="font-mono font-bold text-teal-700 dark:text-teal-300">{item.incident_id}</span>
                    <span className="text-[10px] font-semibold text-teal-700 dark:text-teal-300">
                      {item.hindsight_retained ? "Retained in Hindsight" : "Pending Sync"}
                    </span>
                  </div>
                  <p className="mt-1.5 text-slate-800 dark:text-slate-200 line-clamp-2">{item.root_cause}</p>
                  <div className="mt-2 flex items-center justify-between text-slate-600 dark:text-slate-400">
                    <span>Runbook: {item.runbook_used}</span>
                    <span>{item.recovery_time_minutes}m MTTR</span>
                  </div>
                </div>
              ))}
            </div>
          )}
        </div>
      </div>
    </div>
  );
}
