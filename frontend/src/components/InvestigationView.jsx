import React from "react";
import {
  AlertOctagon,
  Brain,
  CheckCircle2,
  Eye,
  FileSearch,
  RefreshCw,
  ShieldCheck,
  Sparkles,
  Wrench,
} from "lucide-react";
import { EmptyState, SeverityBadge, StatusBadge } from "./Badges";

export default function InvestigationView({
  incident,
  onInvestigate,
  onNavigate,
  busyAction,
}) {
  if (!incident) {
    return (
      <EmptyState
        icon={FileSearch}
        title="No incident selected"
        description="Select an incident from the Overview queue or submit a new incident to inspect logs, Hindsight memory matches, and root cause hypotheses."
        action={
          <button
            onClick={() => onNavigate("overview")}
            className="rounded-lg bg-cyan-600 px-4 py-2 text-sm font-semibold text-white hover:bg-cyan-500"
          >
            Go to Command Center
          </button>
        }
      />
    );
  }

  const inv = incident.investigation;
  const diag = inv?.diagnosis;

  return (
    <div className="space-y-6">
      {/* Header banner */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:shadow-none dark:border-slate-800 dark:bg-[#0d1424]">
        <div className="flex flex-col gap-3 lg:flex-row lg:items-center lg:justify-between">
          <div>
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-mono text-sm font-bold text-cyan-700 dark:text-cyan-300">{incident.id}</span>
              <SeverityBadge severity={incident.severity} />
              <StatusBadge status={incident.status} />
              <span className="rounded border border-slate-200 bg-slate-100 px-2 py-0.5 text-xs text-slate-700 dark:border-transparent dark:bg-slate-800 dark:text-slate-300">
                {incident.service} · {incident.environment}
              </span>
              <span className="rounded border border-slate-200 bg-slate-100 px-2 py-0.5 text-xs text-slate-700 dark:border-transparent dark:bg-slate-800 dark:text-slate-300">
                {incident.category}
              </span>
            </div>
            <h2 className="mt-2 text-xl font-bold text-slate-900 dark:text-white">{incident.title}</h2>
            <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">{incident.description}</p>
          </div>
          <div className="flex flex-wrap gap-2">
            <button
              onClick={() => onInvestigate(incident.id)}
              disabled={!!busyAction}
              className="inline-flex items-center gap-2 rounded-lg bg-cyan-600 px-4 py-2 text-sm font-semibold text-white hover:bg-cyan-500 disabled:opacity-50"
            >
              <RefreshCw className={`h-4 w-4 ${busyAction ? "animate-spin" : ""}`} />
              {inv ? "Re-Run Investigation" : "Investigate with Hindsight + Groq"}
            </button>
            {incident.remediations?.length > 0 && (
              <button
                onClick={() => onNavigate("remediation")}
                className="inline-flex items-center gap-2 rounded-lg border border-amber-300 bg-amber-50 px-4 py-2 text-sm font-semibold text-amber-800 hover:bg-amber-100 dark:border-amber-500/40 dark:bg-amber-500/15 dark:text-amber-200 dark:hover:bg-amber-500/25"
              >
                <Wrench className="h-4 w-4" />
                Review Remediation Plan ({incident.remediations.length})
              </button>
            )}
          </div>
        </div>

        {/* Security shields */}
        {(incident.redacted_secret_count > 0 || incident.injection_detected) && (
          <div className="mt-4 flex flex-wrap gap-3 rounded-lg border border-emerald-200 bg-emerald-50 p-3 text-xs text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-200">
            <ShieldCheck className="h-4 w-4 shrink-0 text-emerald-600 dark:text-emerald-400" />
            {incident.redacted_secret_count > 0 && (
              <span>
                <strong>Secret Redaction Active:</strong> Scrubbed {incident.redacted_secret_count} sensitive credential(s)/PII before LLM & Hindsight processing.
              </span>
            )}
            {incident.injection_detected && (
              <span className="text-amber-800 dark:text-amber-200">
                <strong>Prompt Injection Neutralized:</strong> Embedded override instructions in logs were quarantined as untrusted data.
              </span>
            )}
          </div>
        )}
      </div>

      {/* Two-Column Investigation Workspace */}
      <div className="grid grid-cols-1 gap-6 xl:grid-cols-2">
        {/* Left: Observed Facts, Rule Severity, Sanitized Logs */}
        <div className="space-y-5">
          <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:shadow-none dark:border-slate-800 dark:bg-[#0d1424]">
            <h3 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-slate-700 dark:text-slate-300">
              <Eye className="h-4 w-4 text-sky-600 dark:text-sky-400" />
              Observed Facts & Deterministic Triage
            </h3>
            <div className="mt-3 rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs text-slate-700 dark:border-slate-800 dark:bg-slate-950/70 dark:text-slate-300">
              <div>
                <strong className="text-slate-900 dark:text-white">Severity Rule Rationale:</strong>{" "}
                {incident.severity_rationale}
              </div>
              {incident.symptoms?.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {incident.symptoms.map((s) => (
                    <span
                      key={s}
                      className="rounded border border-sky-200 bg-sky-50 px-2 py-0.5 text-sky-800 dark:border-transparent dark:bg-sky-500/15 dark:text-sky-200"
                    >
                      {s}
                    </span>
                  ))}
                </div>
              )}
              {incident.error_signatures?.length > 0 && (
                <div className="mt-2 flex flex-wrap gap-1.5">
                  {incident.error_signatures.map((sig) => (
                    <span
                      key={sig}
                      className="rounded border border-purple-200 bg-purple-50 px-2 py-0.5 font-mono text-[11px] text-purple-800 dark:border-purple-500/30 dark:bg-purple-500/10 dark:text-purple-200"
                    >
                      {sig}
                    </span>
                  ))}
                </div>
              )}
            </div>

            <div className="mt-4">
              <div className="text-xs font-medium text-slate-600 dark:text-slate-400 mb-1.5">
                Sanitized Logs (Untrusted Evidence)
              </div>
              <pre className="max-h-60 overflow-auto rounded-lg border border-slate-200 bg-slate-50 p-3 font-mono text-xs text-slate-800 whitespace-pre-wrap dark:border-slate-800 dark:bg-slate-950 dark:text-slate-300">
                {incident.sanitized_logs || "No raw logs attached."}
              </pre>
            </div>
          </div>

          {/* Hindsight Recall & Reflect */}
          <div className="rounded-xl border border-cyan-200 bg-cyan-50/40 p-5 shadow-sm dark:shadow-none dark:border-cyan-500/30 dark:bg-[#0c1629]">
            <div className="flex items-center justify-between">
              <h3 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-cyan-800 dark:text-cyan-300">
                <Brain className="h-4 w-4" />
                Hindsight Operational Memory Recall
              </h3>
              {inv && (
                <span className="rounded border border-cyan-200 bg-cyan-100/80 px-2 py-0.5 text-[11px] font-medium text-cyan-800 dark:border-transparent dark:bg-cyan-500/15 dark:text-cyan-200">
                  {inv.hindsight_status}
                </span>
              )}
            </div>

            {!inv ? (
              <p className="mt-3 text-sm text-slate-600 dark:text-slate-400">
                Click "Investigate with Hindsight + Groq" to query historical operational memories.
              </p>
            ) : inv.hindsight_matches?.length === 0 ? (
              <div className="mt-3 rounded-lg border border-slate-200 bg-white p-4 text-xs text-slate-700 dark:border-slate-700 dark:bg-slate-900/60 dark:text-slate-300">
                <strong className="text-amber-700 dark:text-amber-300">Cold Start / No Matching Memory Found:</strong>{" "}
                Hindsight returned zero matching historical incidents. The agent is relying solely on current observations and safe general diagnostics.
              </div>
            ) : (
              <div className="mt-3 space-y-3">
                {inv.hindsight_matches.map((m, idx) => (
                  <div
                    key={m.memory_id || idx}
                    className="rounded-lg border border-cyan-200 bg-white p-3 text-xs dark:border-cyan-500/25 dark:bg-slate-950/70"
                  >
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <span className="font-mono font-bold text-cyan-700 dark:text-cyan-300">
                        {m.source_incident_id || m.document_id || "Historical Memory"}
                      </span>
                      <div className="flex items-center gap-2">
                        {m.runbook_id && (
                          <span className="rounded border border-teal-200 bg-teal-50 px-2 py-0.5 text-teal-800 dark:border-transparent dark:bg-teal-500/20 dark:text-teal-200">
                            Runbook: {m.runbook_id}
                          </span>
                        )}
                        {m.outcome && (
                          <span className="rounded border border-emerald-200 bg-emerald-50 px-2 py-0.5 text-emerald-800 dark:border-transparent dark:bg-emerald-500/20 dark:text-emerald-200">
                            {m.outcome}
                          </span>
                        )}
                      </div>
                    </div>
                    {m.root_cause && (
                      <div className="mt-1.5 text-slate-800 dark:text-slate-200">
                        <strong>Verified Root Cause:</strong> {m.root_cause}
                      </div>
                    )}
                    <p className="mt-1 text-slate-600 dark:text-slate-400 whitespace-pre-wrap line-clamp-4">{m.text}</p>
                  </div>
                ))}
                {inv.hindsight_reflect_summary && (
                  <div className="rounded-lg border border-teal-200 bg-teal-50 p-3 text-xs text-teal-900 dark:border-teal-500/30 dark:bg-teal-500/10 dark:text-teal-100">
                    <strong className="block text-teal-800 dark:text-teal-300 mb-1">Hindsight Reflect Synthesis:</strong>
                    {inv.hindsight_reflect_summary}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        {/* Right: Comparative Diagnosis & Epistemic Separation */}
        <div className="space-y-5">
          {!diag ? (
            <div className="rounded-xl border border-slate-200 bg-white p-6 text-sm text-slate-600 shadow-sm dark:shadow-none dark:border-slate-800 dark:bg-[#0d1424] dark:text-slate-400">
              Run investigation to generate comparative root-cause hypotheses and ranked remediation actions.
            </div>
          ) : (
            <>
              <div className="rounded-xl border border-slate-200 bg-white p-5 space-y-4 shadow-sm dark:shadow-none dark:border-slate-800 dark:bg-[#0d1424]">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <h3 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-slate-900 dark:text-white">
                    <Sparkles className="h-4 w-4 text-indigo-600 dark:text-indigo-400" />
                    Comparative Diagnosis Engine
                  </h3>
                  <div className="flex items-center gap-2 text-xs">
                    <span
                      className={`rounded-full px-2.5 py-0.5 font-semibold border ${
                        diag.memory_assisted
                          ? "bg-teal-50 text-teal-800 border-teal-200 dark:bg-teal-500/20 dark:text-teal-200 dark:border-teal-500/40"
                          : "bg-slate-100 text-slate-700 border-slate-200 dark:border-transparent dark:bg-slate-800 dark:text-slate-300"
                      }`}
                    >
                      {diag.memory_assisted ? "Memory-Assisted Diagnosis" : "Unassisted / Cold Diagnosis"}
                    </span>
                    <span className="rounded border border-slate-200 bg-slate-100 px-2 py-0.5 text-slate-700 dark:border-transparent dark:bg-slate-800 dark:text-slate-300">
                      {diag.llm_provider === "groq" ? `Groq: ${diag.llm_model}` : "Deterministic Fallback"}
                    </span>
                  </div>
                </div>

                {diag.fallback_used && diag.fallback_reason && (
                  <div className="rounded-lg border border-amber-200 bg-amber-50 p-2.5 text-xs text-amber-800 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
                    <strong>Resilience Fallback Notice:</strong> {diag.fallback_reason}
                  </div>
                )}

                <p className="text-sm text-slate-800 dark:text-slate-200">{diag.incident_summary}</p>

                <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs space-y-1.5 dark:border-slate-800 dark:bg-slate-950/60">
                  <div className="text-cyan-700 dark:text-cyan-300 font-semibold">Similarity & Environment Check</div>
                  <p className="text-slate-700 dark:text-slate-300">{diag.similarity_explanation}</p>
                  <p className="text-slate-600 dark:text-slate-400">{diag.environment_compatibility}</p>
                </div>

                {/* Probable Root Causes explicitly labeled Unverified */}
                <div>
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-xs font-semibold uppercase tracking-wider text-slate-600 dark:text-slate-400">
                      Probable Root Causes (AI Hypotheses — Unverified)
                    </span>
                    <span className="text-xs font-medium text-slate-600 dark:text-slate-400">
                      Estimate: {Math.round((diag.confidence_level || 0) * 100)}%
                    </span>
                  </div>
                  <div className="space-y-2.5">
                    {diag.probable_root_causes?.map((h, i) => (
                      <div
                        key={i}
                        className="rounded-lg border border-indigo-200 bg-indigo-50/50 p-3 dark:border-indigo-500/30 dark:bg-indigo-500/5"
                      >
                        <div className="flex flex-wrap items-center justify-between gap-2">
                          <span className="text-sm font-semibold text-slate-900 dark:text-white">{h.cause}</span>
                          <span className="rounded border border-amber-200 bg-amber-50 px-2 py-0.5 text-[10px] font-bold text-amber-800 dark:border-transparent dark:bg-amber-500/20 dark:text-amber-200">
                            {h.status}
                          </span>
                        </div>
                        {h.supporting_historical_incidents?.length > 0 && (
                          <div className="mt-1 text-xs font-medium text-teal-700 dark:text-teal-300">
                            Backed by Hindsight: {h.supporting_historical_incidents.join(", ")}
                          </div>
                        )}
                        {h.environment_match_note && (
                          <div className="mt-1 text-xs text-slate-600 dark:text-slate-400">{h.environment_match_note}</div>
                        )}
                      </div>
                    ))}
                  </div>
                  <p className="mt-1.5 text-[11px] text-slate-500 dark:text-slate-500">{diag.confidence_note}</p>
                </div>

                {/* Previously Failed Fixes Warning */}
                {diag.previously_failed_fixes?.length > 0 && (
                  <div className="rounded-lg border border-red-200 bg-red-50 p-3 dark:border-red-500/40 dark:bg-red-500/10">
                    <div className="flex items-center gap-2 text-xs font-bold uppercase tracking-wider text-red-700 dark:text-red-300">
                      <AlertOctagon className="h-4 w-4" />
                      Do Not Repeat — Previously Failed Fixes from Hindsight
                    </div>
                    <ul className="mt-2 space-y-1.5 text-xs text-red-800 dark:text-red-200">
                      {diag.previously_failed_fixes.map((ff, i) => (
                        <li key={i}>
                          <strong>[{ff.incident_id}] {ff.attempted_fix}:</strong> {ff.why_it_failed}
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* Recommended Read-Only Investigations & Missing Info */}
                <div className="grid grid-cols-1 gap-3 md:grid-cols-2">
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs dark:border-slate-800 dark:bg-slate-950/60">
                    <div className="font-semibold text-slate-800 dark:text-slate-200 mb-1.5">Recommended Safe Checks</div>
                    <ul className="list-disc pl-4 space-y-1 text-slate-600 dark:text-slate-400">
                      {diag.recommended_investigations?.map((step, i) => (
                        <li key={i}>{step}</li>
                      ))}
                    </ul>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 text-xs dark:border-slate-800 dark:bg-slate-950/60">
                    <div className="font-semibold text-slate-800 dark:text-slate-200 mb-1.5">Missing Information</div>
                    <ul className="list-disc pl-4 space-y-1 text-slate-600 dark:text-slate-400">
                      {diag.missing_information?.map((m, i) => (
                        <li key={i}>{m}</li>
                      ))}
                    </ul>
                  </div>
                </div>
              </div>

              <div className="flex justify-end">
                <button
                  onClick={() => onNavigate("remediation")}
                  className="inline-flex items-center gap-2 rounded-lg bg-emerald-600 px-4 py-2 text-sm font-semibold text-white hover:bg-emerald-500"
                >
                  <CheckCircle2 className="h-4 w-4" />
                  Proceed to Human Approval & Safe Simulation
                </button>
              </div>
            </>
          )}
        </div>
      </div>
    </div>
  );
}
