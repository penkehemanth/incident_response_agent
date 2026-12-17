import React, { useState } from "react";
import {
  AlertTriangle,
  Check,
  Clock,
  PlayCircle,
  ShieldAlert,
  ShieldCheck,
  X,
} from "lucide-react";
import { EmptyState, SeverityBadge, StatusBadge } from "./Badges";

export default function RemediationView({
  incident,
  onApprove,
  onExecute,
  onVerify,
  onNavigate,
  busyAction,
}) {
  const [actor, setActor] = useState("On-Call SRE (Hemanth)");
  const [rejectReasons, setRejectReasons] = useState({});
  const [customWebhook, setCustomWebhook] = useState("");
  const [rotateLog, setRotateLog] = useState(false);

  if (!incident) {
    return (
      <EmptyState
        icon={ShieldAlert}
        title="No incident selected"
        description="Select an investigated incident to review ranked remediation steps and execute approved fixes."
        action={
          <button
            onClick={() => onNavigate("overview")}
            className="rounded-lg bg-cyan-600 px-4 py-2 text-sm font-semibold text-white hover:bg-cyan-500"
          >
            Back to Live Monitor
          </button>
        }
      />
    );
  }

  const remediations = incident.remediations || [];
  const hasLiveTarget = Boolean(incident.target_id);

  return (
    <div className="space-y-6">
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:shadow-none dark:border-slate-800 dark:bg-[#0d1424]">
        <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
          <div>
            <div className="flex items-center gap-2">
              <span className="font-mono text-sm font-bold text-cyan-700 dark:text-cyan-300">{incident.id}</span>
              <SeverityBadge severity={incident.severity} />
              <StatusBadge status={incident.status} />
            </div>
            <h2 className="mt-1.5 text-lg font-bold text-slate-900 dark:text-white">
              Human Approval Center & Real Allowlisted Execution
            </h2>
            <p className="mt-1 text-xs text-slate-600 dark:text-slate-400">
              Actions execute real allowlisted HTTP remediation webhooks or log rotations ONLY after explicit human approval, followed by a real live HTTP verification probe.
            </p>
          </div>
          <div className="flex flex-col gap-2 sm:flex-row sm:items-end">
            <div>
              <label htmlFor="sre-actor" className="block text-[11px] text-slate-600 dark:text-slate-400">
                Engineer Identity (Audit Trail)
              </label>
              <input
                id="sre-actor"
                type="text"
                value={actor}
                onChange={(e) => setActor(e.target.value)}
                className="mt-0.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-white"
              />
            </div>
            <div>
              <label htmlFor="custom-webhook" className="block text-[11px] text-slate-600 dark:text-slate-400">
                Optional Allowlisted Webhook Override
              </label>
              <input
                id="custom-webhook"
                type="text"
                placeholder="Default from target remediation map"
                value={customWebhook}
                onChange={(e) => setCustomWebhook(e.target.value)}
                className="mt-0.5 rounded-lg border border-slate-300 bg-white px-3 py-1.5 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-white"
              />
            </div>
            <label className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-slate-50 px-3 py-1.5 text-xs text-slate-700 cursor-pointer dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300">
              <input
                type="checkbox"
                checked={rotateLog}
                onChange={(e) => setRotateLog(e.target.checked)}
              />
              Archive & Rotate Log
            </label>
          </div>
        </div>
      </div>

      {remediations.length === 0 ? (
        <EmptyState
          icon={ShieldAlert}
          title="No remediation proposals yet"
          description="Run Investigation first so the agent analyzes logs and Hindsight before proposing actions."
        />
      ) : (
        <div className="space-y-4">
          {remediations.map((rem) => {
            const canApproveOrReject = rem.status === "Pending Approval" || rem.status === "Proposed";
            const canExecute = rem.status === "Approved";
            const canVerify = rem.status === "Executed" || rem.status === "Simulated";

            return (
              <div
                key={rem.id}
                className="rounded-xl border border-slate-200 bg-white p-5 space-y-4 shadow-sm dark:shadow-none dark:border-slate-800 dark:bg-[#0d1424]"
              >
                <div className="flex flex-wrap items-start justify-between gap-3">
                  <div>
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="rounded border border-cyan-200 bg-cyan-50 px-2 py-0.5 text-xs font-bold text-cyan-800 dark:border-transparent dark:bg-cyan-500/20 dark:text-cyan-300">
                        Rank #{rem.rank}
                      </span>
                      <span className="font-mono text-xs text-slate-700 dark:text-slate-300">
                        {rem.runbook_id} ({rem.runbook_version})
                      </span>
                      <StatusBadge status={rem.status} />
                      {rem.supporting_incident_id && (
                        <span className="rounded border border-teal-200 bg-teal-50 px-2 py-0.5 text-[11px] font-medium text-teal-800 dark:border-teal-500/40 dark:bg-teal-500/15 dark:text-teal-200">
                          Hindsight Match: {rem.supporting_incident_id} ({rem.historical_outcome})
                        </span>
                      )}
                    </div>
                    <h3 className="mt-2 text-base font-bold text-slate-900 dark:text-white">{rem.action_title}</h3>
                    <p className="mt-1 text-sm text-slate-600 dark:text-slate-300">{rem.action_description}</p>
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-3 md:grid-cols-3 text-xs">
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950/60">
                    <div className="font-semibold text-slate-800 dark:text-slate-300">Rationale & Impact</div>
                    <p className="mt-1 text-slate-600 dark:text-slate-400">{rem.rationale}</p>
                    <p className="mt-1.5 font-medium text-emerald-700 dark:text-emerald-300">Expected: {rem.expected_impact}</p>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950/60">
                    <div className="font-semibold text-slate-800 dark:text-slate-300">Verification Checks</div>
                    <ul className="mt-1 list-disc pl-4 space-y-1 text-slate-600 dark:text-slate-400">
                      {rem.verification_steps?.map((v, idx) => <li key={idx}>{v}</li>)}
                    </ul>
                  </div>
                  <div className="rounded-lg border border-slate-200 bg-slate-50 p-3 dark:border-slate-800 dark:bg-slate-950/60">
                    <div className="font-semibold text-slate-800 dark:text-slate-300">Rollback Procedure</div>
                    <p className="mt-1 text-slate-600 dark:text-slate-400">{rem.rollback_procedure}</p>
                  </div>
                </div>

                <div className="flex flex-wrap items-center justify-between gap-3 border-t border-slate-200 pt-3 dark:border-slate-800">
                  <div className="text-xs text-slate-600 dark:text-slate-400">
                    {rem.approved_by && (
                      <span>
                        Decision by <strong className="text-slate-900 dark:text-slate-200">{rem.approved_by}</strong>
                        {rem.rejection_reason ? ` — Rejected: ${rem.rejection_reason}` : ""}
                      </span>
                    )}
                  </div>

                  <div className="flex flex-wrap items-center gap-2">
                    {canApproveOrReject && (
                      <>
                        <input
                          type="text"
                          aria-label={`Rejection reason for ${rem.id}`}
                          placeholder="Rejection reason (required if rejecting)"
                          value={rejectReasons[rem.id] || ""}
                          onChange={(e) => setRejectReasons({ ...rejectReasons, [rem.id]: e.target.value })}
                          className="rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 dark:border-slate-700 dark:bg-slate-950 dark:text-white"
                        />
                        <button
                          onClick={() =>
                            onApprove(incident.id, {
                              remediation_id: rem.id,
                              decision: "REJECT",
                              actor,
                              reason: rejectReasons[rem.id] || "",
                            })
                          }
                          disabled={!!busyAction}
                          className="inline-flex items-center gap-1 rounded-lg border border-rose-200 bg-rose-50 px-3 py-1.5 text-xs font-semibold text-rose-700 hover:bg-rose-100 dark:border-rose-500/40 dark:bg-rose-500/15 dark:text-rose-200"
                        >
                          <X className="h-3.5 w-3.5" />
                          Reject
                        </button>
                        <button
                          onClick={() =>
                            onApprove(incident.id, {
                              remediation_id: rem.id,
                              decision: "APPROVE",
                              actor,
                              reason: "Approved via IncidentIQ Real SRE Gate",
                            })
                          }
                          disabled={!!busyAction}
                          className="inline-flex items-center gap-1 rounded-lg bg-blue-600 px-3 py-1.5 text-xs font-semibold text-white hover:bg-blue-500"
                        >
                          <Check className="h-3.5 w-3.5" />
                          Approve Fix
                        </button>
                      </>
                    )}

                    {canExecute && (
                      <button
                        onClick={() =>
                          onExecute(incident.id, {
                            remediation_id: rem.id,
                            actor,
                            custom_webhook_url: customWebhook.trim() || null,
                            rotate_log_if_applicable: rotateLog,
                          })
                        }
                        disabled={!!busyAction}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-purple-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-purple-500"
                      >
                        <PlayCircle className="h-4 w-4" />
                        Execute Real Approved Action
                      </button>
                    )}

                    {canVerify && (
                      <>
                        {hasLiveTarget ? (
                          <button
                            onClick={() =>
                              onVerify(incident.id, {
                                remediation_id: rem.id,
                                actor,
                                passed: null,
                                verification_notes: "",
                              })
                            }
                            disabled={!!busyAction}
                            className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-emerald-500"
                          >
                            <ShieldCheck className="h-4 w-4" />
                            Run Live HTTP Verification Probe
                          </button>
                        ) : (
                          <>
                            <button
                              onClick={() =>
                                onVerify(incident.id, {
                                  remediation_id: rem.id,
                                  actor,
                                  passed: false,
                                  verification_notes: "Issue persisted after remediation.",
                                })
                              }
                              className="inline-flex items-center gap-1 rounded-lg border border-red-200 bg-red-50 px-3 py-1.5 text-xs font-semibold text-red-700"
                            >
                              <AlertTriangle className="h-3.5 w-3.5" />
                              Mark Failed
                            </button>
                            <button
                              onClick={() =>
                                onVerify(incident.id, {
                                  remediation_id: rem.id,
                                  actor,
                                  passed: true,
                                  verification_notes: "Manually verified healthy.",
                                })
                              }
                              className="inline-flex items-center gap-1.5 rounded-lg bg-emerald-600 px-4 py-1.5 text-xs font-semibold text-white"
                            >
                              <ShieldCheck className="h-4 w-4" />
                              Confirm Resolved
                            </button>
                          </>
                        )}
                      </>
                    )}

                    {rem.status === "Verified" && (
                      <button
                        onClick={() => onNavigate("postmortem")}
                        className="inline-flex items-center gap-1.5 rounded-lg bg-teal-600 px-4 py-1.5 text-xs font-semibold text-white hover:bg-teal-500"
                      >
                        Complete Post-Mortem & Retain to Hindsight →
                      </button>
                    )}
                  </div>
                </div>

                {rem.simulation_result && (
                  <div className="rounded-lg border border-purple-200 bg-purple-50/70 p-3 text-xs space-y-2 dark:border-purple-500/30 dark:bg-purple-950/20">
                    <div className="flex items-center justify-between">
                      <span className="font-semibold text-purple-800 dark:text-purple-200">
                        Live Execution Output ({rem.simulation_result.mode})
                      </span>
                      <StatusBadge status={rem.simulation_result.status === "SUCCESS" ? "Verified" : "Failed"} />
                    </div>
                    <ul className="space-y-1 font-mono text-[11px] text-slate-700 dark:text-slate-300">
                      {rem.simulation_result.steps_executed?.map((st, idx) => <li key={idx}>{st}</li>)}
                    </ul>
                    {rem.simulation_result.webhook_response && (
                      <div className="rounded border border-slate-200 bg-white p-2 font-mono text-[11px] dark:border-transparent dark:bg-slate-950/70">
                        Response: {JSON.stringify(rem.simulation_result.webhook_response)}
                      </div>
                    )}
                    <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 pt-1">
                      <div className="rounded border border-slate-200 bg-white p-2 dark:border-transparent dark:bg-slate-950/70">
                        <span className="text-slate-500">Before: </span>
                        <code className="text-rose-700 dark:text-rose-300">{JSON.stringify(rem.simulation_result.pre_metrics)}</code>
                      </div>
                      <div className="rounded border border-slate-200 bg-white p-2 dark:border-transparent dark:bg-slate-950/70">
                        <span className="text-slate-500">After: </span>
                        <code className="text-emerald-700 dark:text-emerald-300">{JSON.stringify(rem.simulation_result.post_metrics)}</code>
                      </div>
                    </div>
                    <div className="font-medium text-emerald-700 dark:text-emerald-300">{rem.simulation_result.health_check}</div>
                  </div>
                )}

                {rem.verification_result && (
                  <div
                    className={`rounded-lg border p-3 text-xs ${
                      rem.verification_result.passed
                        ? "border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-500/30 dark:bg-emerald-500/10 dark:text-emerald-200"
                        : "border-red-200 bg-red-50 text-red-800 dark:border-red-500/30 dark:bg-red-500/10 dark:text-red-200"
                    }`}
                  >
                    <strong>Verification Result:</strong> {rem.verification_result.notes}
                  </div>
                )}
              </div>
            );
          })}
        </div>
      )}

      {incident.audit_logs?.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:shadow-none dark:border-slate-800 dark:bg-[#0d1424]">
          <h3 className="flex items-center gap-2 text-sm font-semibold uppercase tracking-wider text-slate-700 dark:text-slate-300 mb-3">
            <Clock className="h-4 w-4 text-slate-500" />
            Immutable Audit Trail
          </h3>
          <div className="space-y-2 max-h-64 overflow-auto">
            {incident.audit_logs.map((a) => (
              <div
                key={a.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-slate-200 bg-slate-50 px-3 py-2 text-xs dark:border-slate-800/80 dark:bg-slate-950/50"
              >
                <div className="flex items-center gap-2">
                  <span className="font-mono font-semibold text-cyan-700 dark:text-cyan-300">{a.event_type}</span>
                  <span className="text-slate-600 dark:text-slate-400">by {a.actor}</span>
                </div>
                <span className="font-mono text-[11px] text-slate-500">{new Date(a.created_at).toLocaleString()}</span>
              </div>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
