import React, { useState } from "react";
import { FileUp, Send, Terminal } from "lucide-react";

export default function IntakeView({ presets, onCreateIncident, onUploadIncident, busyAction }) {
  const [form, setForm] = useState({
    incident_id: "",
    title: "",
    service: "Payment API",
    environment: "production",
    description: "",
    logs: "",
    cpu: "",
    memory: "",
    latency_ms: "",
    error_rate_pct: "",
    active_connections: "",
    max_connections: "",
    auto_investigate: true,
  });
  const [selectedFile, setSelectedFile] = useState(null);

  const loadPresetIntoForm = (preset) => {
    const p = preset.payload;
    setForm({
      incident_id: p.incident_id || "",
      title: p.title || "",
      service: p.service || "Payment API",
      environment: p.environment || "production",
      description: p.description || "",
      logs: Array.isArray(p.logs) ? p.logs.join("\n") : p.logs || "",
      cpu: p.metrics?.cpu ?? "",
      memory: p.metrics?.memory ?? "",
      latency_ms: p.metrics?.latency_ms ?? "",
      error_rate_pct: p.metrics?.error_rate_pct ?? "",
      active_connections: p.metrics?.active_connections ?? "",
      max_connections: p.metrics?.max_connections ?? "",
      auto_investigate: true,
    });
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    if (selectedFile) {
      const fd = new FormData();
      if (form.incident_id.trim()) fd.append("incident_id", form.incident_id.trim());
      fd.append("title", form.title);
      fd.append("service", form.service);
      fd.append("environment", form.environment);
      fd.append("description", form.description);
      fd.append("logs_text", form.logs);
      if (form.cpu !== "") fd.append("cpu", form.cpu);
      if (form.memory !== "") fd.append("memory", form.memory);
      if (form.latency_ms !== "") fd.append("latency_ms", form.latency_ms);
      if (form.error_rate_pct !== "") fd.append("error_rate_pct", form.error_rate_pct);
      fd.append("auto_investigate", String(form.auto_investigate));
      fd.append("file", selectedFile);
      await onUploadIncident(fd);
      setSelectedFile(null);
      return;
    }

    const num = (v) => (v === "" || v === null ? null : Number(v));
    await onCreateIncident({
      incident_id: form.incident_id.trim() || null,
      title: form.title,
      service: form.service,
      environment: form.environment,
      description: form.description,
      logs: form.logs,
      metrics: {
        cpu: num(form.cpu),
        memory: num(form.memory),
        latency_ms: num(form.latency_ms),
        error_rate_pct: num(form.error_rate_pct),
        active_connections: num(form.active_connections),
        max_connections: num(form.max_connections),
      },
      is_synthetic: true,
      auto_investigate: form.auto_investigate,
    });
  };

  const inputCls =
    "mt-1 w-full rounded-lg border border-slate-300 bg-white px-3 py-2 text-sm text-slate-900 placeholder:text-slate-400 focus:border-cyan-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-white dark:placeholder:text-slate-500";

  return (
    <div className="space-y-6">
      {presets?.length > 0 && (
        <div className="rounded-xl border border-slate-200 bg-white p-5 shadow-sm dark:shadow-none dark:border-slate-800 dark:bg-[#0d1424]">
          <h2 className="text-base font-semibold text-slate-900 dark:text-white">Load Scenario into Form</h2>
          <div className="mt-3 flex flex-wrap gap-2">
            {presets.map((p) => (
              <button
                key={p.preset_key}
                type="button"
                onClick={() => loadPresetIntoForm(p)}
                className="rounded-lg border border-slate-300 bg-slate-50 px-3 py-1.5 text-xs font-medium text-cyan-700 hover:border-cyan-500/60 hover:bg-cyan-50 dark:border-slate-700 dark:bg-slate-900 dark:text-cyan-300"
              >
                {p.label}
              </button>
            ))}
          </div>
        </div>
      )}

      <form
        onSubmit={handleSubmit}
        className="rounded-xl border border-slate-200 bg-white p-6 space-y-5 shadow-sm dark:shadow-none dark:border-slate-800 dark:bg-[#0d1424]"
      >
        <div className="flex flex-wrap items-center justify-between gap-2">
          <h2 className="flex items-center gap-2 text-lg font-semibold text-slate-900 dark:text-white">
            <Terminal className="h-5 w-5 text-cyan-600 dark:text-cyan-400" />
            Live Incident Intake & Log Ingestion
          </h2>
          <span className="rounded-full border border-slate-200 bg-slate-100 px-2.5 py-1 text-[11px] text-slate-700 dark:border-transparent dark:bg-slate-800 dark:text-slate-300">
            Secrets & Prompt-Injection Auto-Sanitized
          </span>
        </div>

        <div className="grid grid-cols-1 gap-4 md:grid-cols-4">
          <div>
            <label htmlFor="intake-id" className="block text-xs font-medium text-slate-600 dark:text-slate-400">
              Incident ID (optional)
            </label>
            <input
              id="intake-id"
              name="incident_id"
              type="text"
              placeholder="Auto (e.g. INC-101)"
              value={form.incident_id}
              onChange={(e) => setForm({ ...form, incident_id: e.target.value })}
              className={inputCls}
            />
          </div>
          <div className="md:col-span-2">
            <label htmlFor="intake-service" className="block text-xs font-medium text-slate-600 dark:text-slate-400">
              Service Name *
            </label>
            <input
              id="intake-service"
              name="service"
              required
              type="text"
              value={form.service}
              onChange={(e) => setForm({ ...form, service: e.target.value })}
              className={inputCls}
            />
          </div>
          <div>
            <label htmlFor="intake-env" className="block text-xs font-medium text-slate-600 dark:text-slate-400">
              Environment
            </label>
            <select
              id="intake-env"
              name="environment"
              value={form.environment}
              onChange={(e) => setForm({ ...form, environment: e.target.value })}
              className={inputCls}
            >
              <option value="production">production</option>
              <option value="staging">staging</option>
              <option value="canary">canary</option>
            </select>
          </div>
        </div>

        <div>
          <label htmlFor="intake-title" className="block text-xs font-medium text-slate-600 dark:text-slate-400">
            Incident Title *
          </label>
          <input
            id="intake-title"
            name="title"
            required
            type="text"
            placeholder="e.g., Payment API returning HTTP 503 timeouts"
            value={form.title}
            onChange={(e) => setForm({ ...form, title: e.target.value })}
            className={inputCls}
          />
        </div>

        <div>
          <label htmlFor="intake-desc" className="block text-xs font-medium text-slate-600 dark:text-slate-400">
            Incident Description & Symptoms *
          </label>
          <textarea
            id="intake-desc"
            name="description"
            required
            rows={2}
            placeholder="Describe what customers/alerts are seeing..."
            value={form.description}
            onChange={(e) => setForm({ ...form, description: e.target.value })}
            className={inputCls}
          />
        </div>

        <div className="grid grid-cols-1 gap-4 lg:grid-cols-3">
          <div className="lg:col-span-2">
            <label htmlFor="intake-logs" className="block text-xs font-medium text-slate-600 dark:text-slate-400">
              Raw Error Logs (Paste text / JSON / CSV)
            </label>
            <textarea
              id="intake-logs"
              name="logs"
              rows={6}
              placeholder="2026-12-17T10:01:12Z [ERROR] PaymentService HTTP Status: 503..."
              value={form.logs}
              onChange={(e) => setForm({ ...form, logs: e.target.value })}
              className="mt-1 w-full rounded-lg border border-slate-300 bg-slate-50 p-3 font-mono text-xs text-slate-900 focus:border-cyan-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-200"
            />
          </div>
          <div>
            <span className="block text-xs font-medium text-slate-600 dark:text-slate-400">
              Or Upload Log File (.log, .txt, .csv, .json)
            </span>
            <label className="mt-1 flex h-[138px] cursor-pointer flex-col items-center justify-center rounded-lg border border-dashed border-slate-300 bg-slate-50 p-4 text-center hover:border-cyan-500 dark:border-slate-700 dark:bg-slate-950/70 dark:hover:border-cyan-500/60">
              <FileUp className="h-6 w-6 text-cyan-600 dark:text-cyan-400" />
              <span className="mt-2 text-xs text-slate-700 dark:text-slate-300">
                {selectedFile ? selectedFile.name : "Click to attach CSV / JSON / TXT logs"}
              </span>
              <input
                type="file"
                name="log_file"
                accept=".log,.txt,.csv,.json"
                className="hidden"
                onChange={(e) => setSelectedFile(e.target.files?.[0] || null)}
              />
            </label>
          </div>
        </div>

        <div>
          <span className="block text-xs font-medium text-slate-600 dark:text-slate-400 mb-2">
            Telemetry Metrics (used by deterministic severity rules)
          </span>
          <div className="grid grid-cols-2 gap-3 sm:grid-cols-3 lg:grid-cols-6">
            {[
              ["cpu", "CPU %"],
              ["memory", "Memory %"],
              ["latency_ms", "Latency (ms)"],
              ["error_rate_pct", "Error Rate %"],
              ["active_connections", "Active DB Conn"],
              ["max_connections", "Max DB Conn"],
            ].map(([key, label]) => (
              <div key={key}>
                <label htmlFor={`metric-${key}`} className="block text-[11px] text-slate-600 dark:text-slate-500">
                  {label}
                </label>
                <input
                  id={`metric-${key}`}
                  name={key}
                  type="number"
                  step="any"
                  value={form[key]}
                  onChange={(e) => setForm({ ...form, [key]: e.target.value })}
                  className="mt-1 w-full rounded-lg border border-slate-300 bg-white px-2.5 py-1.5 text-xs text-slate-900 focus:border-cyan-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-white"
                />
              </div>
            ))}
          </div>
        </div>

        <div className="flex flex-wrap items-center justify-between gap-4 border-t border-slate-200 pt-4 dark:border-slate-800">
          <label className="inline-flex items-center gap-2 text-sm text-slate-700 dark:text-slate-300 cursor-pointer">
            <input
              type="checkbox"
              name="auto_investigate"
              checked={form.auto_investigate}
              onChange={(e) => setForm({ ...form, auto_investigate: e.target.checked })}
              className="rounded border-slate-300 bg-white text-cyan-600 dark:border-slate-600 dark:bg-slate-900 dark:text-cyan-500"
            />
            Immediately trigger Hindsight Recall + Groq Comparative Investigation
          </label>
          <button
            type="submit"
            disabled={!!busyAction}
            className="inline-flex items-center gap-2 rounded-lg bg-cyan-600 px-5 py-2.5 text-sm font-semibold text-white hover:bg-cyan-500 disabled:opacity-50"
          >
            <Send className="h-4 w-4" />
            {busyAction ? "Processing Incident..." : "Submit Incident"}
          </button>
        </div>
      </form>
    </div>
  );
}
