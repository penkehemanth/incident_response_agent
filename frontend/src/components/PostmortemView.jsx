import React, { useEffect, useState } from "react";
import { BookCheck, Brain, CheckCircle2, History } from "lucide-react";
import { EmptyState, StatusBadge } from "./Badges";

export default function PostmortemView({
  incident,
  history,
  onSubmitPostmortem,
  onSelectIncident,
  onNavigate,
  busyAction,
}) {
  const verifiedRem = incident?.remediations?.find((r) => r.status === "Verified") || incident?.remediations?.[0];
  const failedRems = (incident?.remediations || []).filter((r) => r.status === "Failed" || r.status === "Rejected");
  const primaryHyp = incident?.investigation?.diagnosis?.probable_root_causes?.[0]?.cause || "";

  const [form, setForm] = useState({
    actual_root_cause: "",
    ai_hypothesis_matched: true,
    investigation_performed: "",
    successful_remediation: "",
    failed_attempts_text: "",
    runbook_used: "DB-CONNECTION-01",
    runbook_version: "v1.2",
    recovery_time_minutes: 12,
    outcome: "RESOLVED",
    recurred: false,
    engineer_feedback: "",
    lessons_learned: "",
    verified_by: "On-Call SRE (Hemanth)",
  });

  useEffect(() => {
    if (!incident) return;
    if (incident.postmortem) {
      const pm = incident.postmortem;
      setForm({
        actual_root_cause: pm.actual_root_cause,
        ai_hypothesis_matched: pm.ai_hypothesis_matched,
        investigation_performed: pm.investigation_performed,
        successful_remediation: pm.successful_remediation,
        failed_attempts_text: (pm.failed_attempts || []).join("\n"),
        runbook_used: pm.runbook_used,
        runbook_version: pm.runbook_version || "v1.0",
        recovery_time_minutes: pm.recovery_time_minutes,
        outcome: pm.outcome,
        recurred: pm.recurred,
        engineer_feedback: pm.engineer_feedback || "",
        lessons_learned: pm.lessons_learned,
        verified_by: pm.verified_by,
      });
    } else {
      setForm({
        actual_root_cause: primaryHyp || `${incident.category} failure in ${incident.service}`,
        ai_hypothesis_matched: true,
        investigation_performed: `Reviewed ${incident.service} sanitized logs (${(incident.symptoms || []).join(", ")}) and Hindsight matches.`,
        successful_remediation: verifiedRem?.action_description || "Applied verified runbook remediation and confirmed health check.",
        failed_attempts_text: failedRems.map((f) => `${f.runbook_id}: ${f.action_title}`).join("\n"),
        runbook_used: verifiedRem?.runbook_id || "DB-CONNECTION-01",
        runbook_version: verifiedRem?.runbook_version || "v1.0",
        recovery_time_minutes: 12,
        outcome: "RESOLVED",
        recurred: false,
        engineer_feedback: "Confirmed root cause and verified service recovery.",
        lessons_learned: `Retain verified pattern for ${incident.service} so future occurrences recall ${verifiedRem?.runbook_id || "the working runbook"} immediately.`,
        verified_by: "On-Call SRE (Hemanth)",
      });
    }
  }, [incident?.id]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (!incident) return;
    const failed_attempts = form.failed_attempts_text
      .split("\n")
      .map((s) => s.trim())
      .filter(Boolean);

    await onSubmitPostmortem(incident.id, {
      actual_root_cause: form.actual_root_cause,
      ai_hypothesis_matched: form.ai_hypothesis_matched,
      investigation_performed: form.investigation_performed,
      resolution_steps: [form.successful_remediation],
      successful_remediation: form.successful_remediation,
      failed_attempts,
      runbook_used: form.runbook_used,
      runbook_version: form.runbook_version,
      recovery_time_minutes: Number(form.recovery_time_minutes) || 10,
      outcome: form.outcome,
      recurred: form.recurred,
      engineer_feedback: form.engineer_feedback,
      lessons_learned: form.lessons_learned,
      verified_by: form.verified_by,
    });
  };

  const fieldCls =
    "mt-1 w-full rounded-lg border border-slate-300 bg-white p-2.5 text-sm text-slate-900 focus:border-cyan-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-white";
  const smallFieldCls =
    "mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-xs text-slate-900 focus:border-cyan-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-white";

  return (
    <div className="space-y-6">
      {!incident ? (
        <EmptyState
          icon={BookCheck}
          title="Select an incident to record its verified post-mortem"
          description="Only engineer-verified post-mortems are retained into Hindsight operational memory."
        />
      ) : (
        <form
          onSubmit={handleSubmit}
          className="rounded-xl border border-slate-200 bg-white p-6 space-y-5 shadow-sm dark:shadow-none dark:border-slate-800 dark:bg-[#0d1424]"
        >
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div>
              <div className="flex items-center gap-2">
                <span className="font-mono text-sm font-bold text-cyan-700 dark:text-cyan-300">{incident.id}</span>
                <StatusBadge status={incident.status} />
              </div>
              <h2 className="mt-1 text-lg font-bold text-slate-900 dark:text-white">
                Engineer-Verified Post-Mortem & Hindsight Retain
              </h2>
              <p className="text-xs text-slate-600 dark:text-slate-400">
                Confirm or correct the AI hypothesis. Only verified facts, working runbooks, and failed attempts are retained in Hindsight.
              </p>
            </div>
            {incident.postmortem && (
              <div
                className={`rounded-lg border px-3 py-2 text-xs font-medium ${
                  incident.postmortem.hindsight_retained
                    ? "border-teal-200 bg-teal-50 text-teal-800 dark:border-teal-500/40 dark:bg-teal-500/15 dark:text-teal-200"
                    : "border-amber-200 bg-amber-50 text-amber-800 dark:border-amber-500/40 dark:bg-amber-500/15 dark:text-amber-200"
                }`}
              >
                {incident.postmortem.hindsight_retained
                  ? `Retained in Hindsight (${incident.postmortem.hindsight_document_id})`
                  : `Pending Hindsight Sync: ${incident.postmortem.hindsight_error || "Configure HINDSIGHT_API_KEY"}`}
              </div>
            )}
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div>
              <label htmlFor="pm-root-cause" className="block text-xs font-medium text-slate-600 dark:text-slate-400">
                Verified Actual Root Cause *
              </label>
              <textarea
                id="pm-root-cause"
                required
                rows={2}
                value={form.actual_root_cause}
                onChange={(e) => setForm({ ...form, actual_root_cause: e.target.value })}
                className={fieldCls}
              />
            </div>
            <div>
              <label htmlFor="pm-remediation" className="block text-xs font-medium text-slate-600 dark:text-slate-400">
                Successful Remediation *
              </label>
              <textarea
                id="pm-remediation"
                required
                rows={2}
                value={form.successful_remediation}
                onChange={(e) => setForm({ ...form, successful_remediation: e.target.value })}
                className={fieldCls}
              />
            </div>
          </div>

          <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
            <div>
              <label htmlFor="pm-investigation" className="block text-xs font-medium text-slate-600 dark:text-slate-400">
                Investigation Performed *
              </label>
              <textarea
                id="pm-investigation"
                required
                rows={2}
                value={form.investigation_performed}
                onChange={(e) => setForm({ ...form, investigation_performed: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white p-2.5 text-xs text-slate-800 focus:border-cyan-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200"
              />
            </div>
            <div>
              <label htmlFor="pm-failed" className="block text-xs font-medium text-slate-600 dark:text-slate-400">
                Failed Attempts to Avoid Repeating (one per line)
              </label>
              <textarea
                id="pm-failed"
                rows={2}
                placeholder="e.g. Restarted pods without terminating idle DB sessions"
                value={form.failed_attempts_text}
                onChange={(e) => setForm({ ...form, failed_attempts_text: e.target.value })}
                className="mt-1 w-full rounded-lg border border-slate-300 bg-white p-2.5 text-xs text-slate-800 focus:border-cyan-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200"
              />
            </div>
          </div>

          <div className="grid grid-cols-2 gap-4 md:grid-cols-5">
            <div>
              <label htmlFor="pm-runbook" className="block text-xs font-medium text-slate-600 dark:text-slate-400">
                Runbook Used *
              </label>
              <input
                id="pm-runbook"
                required
                type="text"
                value={form.runbook_used}
                onChange={(e) => setForm({ ...form, runbook_used: e.target.value })}
                className={smallFieldCls}
              />
            </div>
            <div>
              <label htmlFor="pm-version" className="block text-xs font-medium text-slate-600 dark:text-slate-400">
                Version
              </label>
              <input
                id="pm-version"
                type="text"
                value={form.runbook_version}
                onChange={(e) => setForm({ ...form, runbook_version: e.target.value })}
                className={smallFieldCls}
              />
            </div>
            <div>
              <label htmlFor="pm-mttr" className="block text-xs font-medium text-slate-600 dark:text-slate-400">
                Recovery Time (min)
              </label>
              <input
                id="pm-mttr"
                required
                type="number"
                min={1}
                value={form.recovery_time_minutes}
                onChange={(e) => setForm({ ...form, recovery_time_minutes: e.target.value })}
                className={smallFieldCls}
              />
            </div>
            <div>
              <label htmlFor="pm-outcome" className="block text-xs font-medium text-slate-600 dark:text-slate-400">
                Outcome
              </label>
              <select
                id="pm-outcome"
                value={form.outcome}
                onChange={(e) => setForm({ ...form, outcome: e.target.value })}
                className={smallFieldCls}
              >
                <option value="RESOLVED">RESOLVED</option>
                <option value="PARTIAL">PARTIAL</option>
                <option value="UNRESOLVED">UNRESOLVED</option>
              </select>
            </div>
            <div>
              <label htmlFor="pm-verified-by" className="block text-xs font-medium text-slate-600 dark:text-slate-400">
                Verified By *
              </label>
              <input
                id="pm-verified-by"
                required
                type="text"
                value={form.verified_by}
                onChange={(e) => setForm({ ...form, verified_by: e.target.value })}
                className={smallFieldCls}
              />
            </div>
          </div>

          <div>
            <label htmlFor="pm-lessons" className="block text-xs font-medium text-slate-600 dark:text-slate-400">
              Lessons Learned *
            </label>
            <textarea
              id="pm-lessons"
              required
              rows={2}
              value={form.lessons_learned}
              onChange={(e) => setForm({ ...form, lessons_learned: e.target.value })}
              className={fieldCls}
            />
          </div>

          <div className="flex flex-wrap items-center justify-between gap-4 border-t border-slate-200 pt-4 dark:border-slate-800">
            <div className="flex flex-wrap gap-4 text-xs text-slate-700 dark:text-slate-300">
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={form.ai_hypothesis_matched}
                  onChange={(e) => setForm({ ...form, ai_hypothesis_matched: e.target.checked })}
                />
                AI hypothesis matched actual root cause
              </label>
              <label className="inline-flex items-center gap-2 cursor-pointer">
                <input
                  type="checkbox"
                  checked={form.recurred}
                  onChange={(e) => setForm({ ...form, recurred: e.target.checked })}
                />
                Recurrence of earlier incident
              </label>
            </div>
            <button
              type="submit"
              disabled={!!busyAction}
              className="inline-flex items-center gap-2 rounded-lg bg-teal-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-teal-500 disabled:opacity-50"
            >
              <Brain className="h-4 w-4" />
              {busyAction ? "Retaining to Hindsight..." : "Verify & Retain to Hindsight"}
            </button>
          </div>
        </form>
      )}

      {/* Incident History Archive */}
      <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:shadow-none dark:border-slate-800 dark:bg-[#0d1424]">
        <h3 className="flex items-center gap-2 text-base font-semibold text-slate-900 dark:text-white mb-4">
          <History className="h-4 w-4 text-teal-600 dark:text-teal-400" />
          Resolved Incidents & Post-Mortem Archive
        </h3>
        {!history?.length ? (
          <p className="text-sm text-slate-600 dark:text-slate-400">No resolved post-mortems recorded yet.</p>
        ) : (
          <div className="overflow-x-auto">
            <table className="w-full text-left text-xs">
              <thead className="border-b border-slate-200 text-slate-600 dark:border-slate-800 dark:text-slate-400">
                <tr>
                  <th className="py-2 pr-3">ID</th>
                  <th className="py-2 pr-3">Service</th>
                  <th className="py-2 pr-3">Verified Root Cause</th>
                  <th className="py-2 pr-3">Runbook</th>
                  <th className="py-2 pr-3">Recalls</th>
                  <th className="py-2 pr-3">Hindsight</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-200 dark:divide-slate-800/70">
                {history.map((h) => (
                  <tr
                    key={h.id}
                    onClick={() => {
                      onSelectIncident(h.id);
                      onNavigate("investigation");
                    }}
                    className="cursor-pointer hover:bg-slate-50 dark:hover:bg-slate-900/70"
                  >
                    <td className="py-2.5 pr-3 font-mono font-bold text-cyan-700 dark:text-cyan-300">{h.id}</td>
                    <td className="py-2.5 pr-3 text-slate-800 dark:text-slate-200">{h.service}</td>
                    <td className="py-2.5 pr-3 text-slate-600 dark:text-slate-300 max-w-md">
                      {h.actual_root_cause || h.description}
                    </td>
                    <td className="py-2.5 pr-3 font-mono text-teal-700 dark:text-teal-300">{h.runbook_used || "—"}</td>
                    <td className="py-2.5 pr-3 text-slate-800 dark:text-slate-200">{h.recall_count ?? 0}</td>
                    <td className="py-2.5 pr-3">
                      {h.hindsight_retained ? (
                        <span className="inline-flex items-center gap-1 font-medium text-teal-700 dark:text-teal-300">
                          <CheckCircle2 className="h-3.5 w-3.5" /> Retained
                        </span>
                      ) : (
                        <span className="font-medium text-amber-700 dark:text-amber-300">Pending Sync</span>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </div>
    </div>
  );
}
