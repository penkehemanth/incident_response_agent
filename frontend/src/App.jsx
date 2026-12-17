import React, { useCallback, useEffect, useState } from "react";
import {
  Activity,
  BarChart2,
  BookCheck,
  Brain,
  FilePlus2,
  FileSearch,
  Moon,
  ShieldCheck,
  Sun,
  Wrench,
} from "lucide-react";
import { api } from "./api";
import OverviewView from "./components/OverviewView";
import IntakeView from "./components/IntakeView";
import InvestigationView from "./components/InvestigationView";
import RemediationView from "./components/RemediationView";
import PostmortemView from "./components/PostmortemView";
import MemoryAnalyticsView from "./components/MemoryAnalyticsView";

const TABS = [
  { id: "overview", label: "Live Monitor", icon: Activity },
  { id: "intake", label: "Log Upload & Intake", icon: FilePlus2 },
  { id: "investigation", label: "Investigation & RCA", icon: FileSearch },
  { id: "remediation", label: "Approve & Execute", icon: Wrench },
  { id: "postmortem", label: "Post-Mortem Loop", icon: BookCheck },
  { id: "memory", label: "Hindsight & Analytics", icon: BarChart2 },
];

export default function App() {
  const [theme, setTheme] = useState(() => {
    try {
      return localStorage.getItem("incidentiq-real-theme") || "dark";
    } catch {
      return "dark";
    }
  });
  const [activeTab, setActiveTab] = useState("overview");
  const [health, setHealth] = useState(null);
  const [analytics, setAnalytics] = useState(null);
  const [targets, setTargets] = useState([]);
  const [autoMonitor, setAutoMonitor] = useState(true);
  const [incidents, setIncidents] = useState([]);
  const [history, setHistory] = useState([]);
  const [memoryStatus, setMemoryStatus] = useState(null);
  const [memoryData, setMemoryData] = useState(null);
  const [selectedId, setSelectedId] = useState(null);
  const [selectedIncident, setSelectedIncident] = useState(null);
  const [busyAction, setBusyAction] = useState("");
  const [banner, setBanner] = useState(null);

  useEffect(() => {
    document.documentElement.classList.toggle("dark", theme === "dark");
    try {
      localStorage.setItem("incidentiq-real-theme", theme);
    } catch {
      // ignore
    }
  }, [theme]);

  const notify = (type, text) => setBanner({ type, text });

  const refreshGlobal = useCallback(async () => {
    const results = await Promise.allSettled([
      api.getHealth(),
      api.getAnalytics(),
      api.listTargets(),
      api.listIncidents(),
      api.getHistory(),
      api.getMemoryStatus(),
      api.listMemoryRecords(),
    ]);

    const [hRes, aRes, tRes, listRes, histRes, mStatRes, mRecRes] = results;

    if (hRes.status === "fulfilled") {
      setHealth(hRes.value);
    } else {
      setHealth(null);
      notify("error", `Backend unreachable: ${hRes.reason?.message || "Health check failed"}`);
      return;
    }

    if (aRes.status === "fulfilled") setAnalytics(aRes.value);
    if (tRes.status === "fulfilled") {
      setTargets(tRes.value.targets || []);
      setAutoMonitor(Boolean(tRes.value.auto_monitor));
    }
    if (listRes.status === "fulfilled") setIncidents(listRes.value.incidents || []);
    if (histRes.status === "fulfilled") setHistory(histRes.value.history || []);
    if (mStatRes.status === "fulfilled") setMemoryStatus(mStatRes.value);
    if (mRecRes.status === "fulfilled") setMemoryData(mRecRes.value);
  }, []);

  const refreshSelected = useCallback(async (id) => {
    if (!id) {
      setSelectedIncident(null);
      return;
    }
    try {
      const detail = await api.getIncident(id);
      setSelectedIncident(detail);
    } catch {
      setSelectedIncident(null);
    }
  }, []);

  useEffect(() => {
    refreshGlobal();
    const timer = setInterval(refreshGlobal, 10000);
    return () => clearInterval(timer);
  }, [refreshGlobal]);

  useEffect(() => {
    refreshSelected(selectedId);
  }, [selectedId, refreshSelected]);

  const runAction = async (key, fn, successMsg, nextTab) => {
    setBusyAction(key);
    try {
      const res = await fn();
      await refreshGlobal();
      const createdId = res?.incident_id || res?.monitor_result?.incident_created || res?.incident_created;
      if (createdId) {
        setSelectedId(createdId);
        await refreshSelected(createdId);
      } else if (selectedId) {
        await refreshSelected(selectedId);
      }
      const msg = typeof successMsg === "function" ? successMsg(res) : successMsg;
      if (msg) notify("success", msg);
      if (nextTab) setActiveTab(nextTab);
      return res;
    } catch (err) {
      notify("error", err.message || "Operation failed");
      return null;
    } finally {
      setBusyAction("");
    }
  };

  const hindsightHealthy = health?.hindsight?.connected;
  const groqReady = health?.groq?.configured;

  return (
    <div className="min-h-screen bg-slate-50 text-slate-900 dark:bg-[#070b14] dark:text-slate-100 flex flex-col transition-colors duration-200">
      <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/95 backdrop-blur dark:border-slate-800 dark:bg-[#0a101f]/95">
        <div className="mx-auto flex max-w-7xl flex-wrap items-center justify-between gap-3 px-4 py-3">
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-lg bg-gradient-to-br from-emerald-500 to-cyan-500 text-slate-950 font-black shadow-sm">
              IQ
            </div>
            <div>
              <div className="flex items-center gap-2">
                <h1 className="text-base font-bold tracking-tight text-slate-900 dark:text-white">
                  IncidentIQ Real
                </h1>
                <span className="rounded border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-[10px] font-semibold uppercase tracking-wider text-emerald-700 dark:border-transparent dark:bg-emerald-500/15 dark:text-emerald-300">
                  Live Site & Log Ops
                </span>
              </div>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                Real HTTP site probes, watched logs, Hindsight memory & allowlisted healing
              </p>
            </div>
          </div>

          <div className="flex flex-wrap items-center gap-2 text-xs">
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 ${
                health?.status === "ok"
                  ? "border-emerald-200 bg-emerald-50 text-emerald-700 dark:border-emerald-500/40 dark:bg-emerald-500/10 dark:text-emerald-300"
                  : "border-red-200 bg-red-50 text-red-700 dark:border-red-500/40 dark:bg-red-500/10 dark:text-red-300"
              }`}
            >
              <span className="h-1.5 w-1.5 rounded-full bg-current" />
              API {health?.status === "ok" ? "Online" : "Offline"}
            </span>
            <span
              title={health?.hindsight?.message || ""}
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 ${
                hindsightHealthy
                  ? "border-cyan-200 bg-cyan-50 text-cyan-700 dark:border-cyan-500/40 dark:bg-cyan-500/10 dark:text-cyan-300"
                  : "border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-500/40 dark:bg-amber-500/10 dark:text-amber-200"
              }`}
            >
              <Brain className="h-3.5 w-3.5" />
              Hindsight: {hindsightHealthy ? "Connected" : health?.hindsight?.mode || "Checking..."}
            </span>
            <span
              className={`inline-flex items-center gap-1.5 rounded-full border px-2.5 py-1 ${
                groqReady
                  ? "border-indigo-200 bg-indigo-50 text-indigo-700 dark:border-indigo-500/40 dark:bg-indigo-500/10 dark:text-indigo-200"
                  : "border-slate-200 bg-slate-100 text-slate-700 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-300"
              }`}
            >
              <ShieldCheck className="h-3.5 w-3.5" />
              {groqReady ? `Groq (${health?.groq?.primary_model})` : "Groq: Deterministic Fallback"}
            </span>
            <button
              type="button"
              onClick={() => setTheme((p) => (p === "dark" ? "light" : "dark"))}
              aria-label={`Switch to ${theme === "dark" ? "light" : "dark"} theme`}
              className="inline-flex items-center gap-1.5 rounded-full border border-slate-300 bg-slate-100 px-3 py-1 font-medium text-slate-700 hover:bg-slate-200 dark:border-slate-700 dark:bg-slate-800 dark:text-slate-200 dark:hover:bg-slate-700"
            >
              {theme === "dark" ? <Sun className="h-3.5 w-3.5 text-amber-400" /> : <Moon className="h-3.5 w-3.5 text-indigo-600" />}
              <span>{theme === "dark" ? "Light" : "Dark"}</span>
            </button>
          </div>
        </div>

        <div className="mx-auto max-w-7xl px-4">
          <nav className="flex gap-1 overflow-x-auto pb-2">
            {TABS.map((t) => {
              const Icon = t.icon;
              const active = activeTab === t.id;
              return (
                <button
                  key={t.id}
                  onClick={() => setActiveTab(t.id)}
                  className={`inline-flex items-center gap-1.5 whitespace-nowrap rounded-lg px-3 py-1.5 text-xs font-medium transition ${
                    active
                      ? "bg-cyan-600 text-white shadow-sm"
                      : "text-slate-600 hover:bg-slate-100 hover:text-slate-900 dark:text-slate-400 dark:hover:bg-slate-800/80 dark:hover:text-slate-200"
                  }`}
                >
                  <Icon className="h-3.5 w-3.5" />
                  {t.label}
                </button>
              );
            })}

            {incidents.length > 0 && (
              <div className="ml-auto flex items-center gap-2 pl-3">
                <span className="text-[11px] text-slate-500">Active Incident:</span>
                <select
                  aria-label="Active Incident"
                  value={selectedId || ""}
                  onChange={(e) => setSelectedId(e.target.value || null)}
                  className="rounded-lg border border-slate-300 bg-white px-2.5 py-1 text-xs font-medium text-cyan-700 dark:border-slate-700 dark:bg-slate-900 dark:text-cyan-300"
                >
                  <option value="">-- Select --</option>
                  {incidents.map((inc) => (
                    <option key={inc.id} value={inc.id}>
                      {inc.id} · {inc.service} ({inc.status})
                    </option>
                  ))}
                </select>
              </div>
            )}
          </nav>
        </div>
      </header>

      <main className="mx-auto w-full max-w-7xl flex-1 px-4 py-6 space-y-5">
        {banner && (
          <div
            className={`flex items-center justify-between rounded-lg border px-4 py-2.5 text-xs ${
              banner.type === "error"
                ? "border-red-200 bg-red-50 text-red-800 dark:border-red-500/40 dark:bg-red-500/10 dark:text-red-200"
                : "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-500/40 dark:bg-emerald-500/10 dark:text-emerald-200"
            }`}
          >
            <span>{banner.text}</span>
            <button onClick={() => setBanner(null)} className="ml-4 underline opacity-80 hover:opacity-100">
              Dismiss
            </button>
          </div>
        )}

        {activeTab === "overview" && (
          <OverviewView
            analytics={analytics}
            incidents={incidents}
            targets={targets}
            autoMonitor={autoMonitor}
            onSelectIncident={setSelectedId}
            onNavigate={setActiveTab}
            onAddTarget={(p) => runAction("add-target", () => api.addTarget(p), "Live monitoring target added.")}
            onDeleteTarget={(id) => runAction("del-target", () => api.deleteTarget(id), `Removed target ${id}.`)}
            onCheckAll={() => runAction("check-all", () => api.checkAllTargets(), "Checked all monitored targets.")}
            onCheckTarget={(id) =>
              runAction(
                `check-${id}`,
                () => api.checkTarget(id),
                (r) =>
                  r?.incident_created
                    ? `Outage detected on ${id} -> opened ${r.incident_created}`
                    : `Target ${id} status: ${r?.probe?.status} (HTTP ${r?.probe?.http_code ?? "ERR"})`
              )
            }
            onToggleMonitor={(enabled) =>
              runAction("toggle-mon", () => api.toggleAutoMonitor(enabled), `Background monitor ${enabled ? "enabled" : "paused"}.`)
            }
            onTriggerSampleFault={(ft) =>
              runAction(
                `fault-${ft}`,
                () => api.triggerSampleFault(ft),
                (r) =>
                  r?.monitor_result?.incident_created
                    ? `Fault '${ft}' detected live -> opened & investigated ${r.monitor_result.incident_created}`
                    : `Target port 9001 updated (${ft}) -> status ${r?.monitor_result?.probe?.status}`,
                ft === "recover-all" ? null : "investigation"
              )
            }
            onResetWorkspace={() => runAction("reset", () => api.resetWorkspace(), "Cleared incidents cleanly.")}
            busyAction={busyAction}
          />
        )}

        {activeTab === "intake" && (
          <IntakeView
            presets={[]}
            onCreateIncident={(p) =>
              runAction("create", () => api.createIncident(p), "Incident submitted and investigated.", "investigation")
            }
            onUploadIncident={(fd) =>
              runAction("upload", () => api.uploadIncident(fd), "Uploaded log file ingested and investigated.", "investigation")
            }
            busyAction={busyAction}
          />
        )}

        {activeTab === "investigation" && (
          <InvestigationView
            incident={selectedIncident}
            onInvestigate={(id) => runAction("investigate", () => api.investigateIncident(id), `Re-investigated ${id}.`)}
            onNavigate={setActiveTab}
            busyAction={busyAction}
          />
        )}

        {activeTab === "remediation" && (
          <RemediationView
            incident={selectedIncident}
            onApprove={(id, p) => runAction("approve", () => api.approveRemediation(id, p), `${p.decision} recorded for ${p.remediation_id}.`)}
            onExecute={(id, p) => runAction("execute", () => api.executeRemediation(id, p), `Executed real action for ${p.remediation_id}. Run live verification next.`)}
            onVerify={(id, p) =>
              runAction(
                "verify",
                () => api.verifyRemediation(id, p),
                (r) =>
                  r?.remediation?.status === "Verified"
                    ? "Live HTTP verification PASSED! Incident RESOLVED."
                    : "Live verification FAILED — target is still unhealthy."
              )
            }
            onNavigate={setActiveTab}
            busyAction={busyAction}
          />
        )}

        {activeTab === "postmortem" && (
          <PostmortemView
            incident={selectedIncident}
            history={history}
            onSubmitPostmortem={(id, p) =>
              runAction("postmortem", () => api.submitPostmortem(id, p), "Verified post-mortem retained into Hindsight.")
            }
            onSelectIncident={setSelectedId}
            onNavigate={setActiveTab}
            busyAction={busyAction}
          />
        )}

        {activeTab === "memory" && (
          <MemoryAnalyticsView
            memoryStatus={memoryStatus}
            memoryData={memoryData}
            analytics={analytics}
            onRecall={(payload) => api.recallMemory(payload)}
            onReflect={(payload) => api.reflectMemory(payload)}
            onSyncPending={() => runAction("sync", () => api.syncPendingMemories(), "Synced pending post-mortems.")}
            onInitBank={() => runAction("bank", () => api.initMemoryBank(), "Initialized incidentiq-real bank in Hindsight.")}
            busyAction={busyAction}
          />
        )}
      </main>
    </div>
  );
}
