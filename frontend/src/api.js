const API_BASE = "/api";

async function request(path, options = {}) {
  const isFormData = options.body instanceof FormData;
  const headers = isFormData
    ? { ...(options.headers || {}) }
    : { "Content-Type": "application/json", ...(options.headers || {}) };

  const res = await fetch(`${API_BASE}${path}`, {
    ...options,
    headers,
  });

  const data = await res.json().catch(() => ({}));
  if (!res.ok) {
    throw new Error(data.detail || data.message || `HTTP ${res.status}`);
  }
  return data;
}

export const api = {
  getHealth: () => request("/health"),
  getAnalytics: () => request("/analytics"),
  listTargets: () => request("/targets"),
  addTarget: (payload) =>
    request("/targets", { method: "POST", body: JSON.stringify(payload) }),
  deleteTarget: (id) =>
    request(`/targets/${encodeURIComponent(id)}`, { method: "DELETE" }),
  checkAllTargets: () =>
    request("/targets/check-all", { method: "POST" }),
  checkTarget: (id) =>
    request(`/targets/${encodeURIComponent(id)}/check`, { method: "POST" }),
  toggleAutoMonitor: (enabled) =>
    request(`/targets/auto-monitor?enabled=${Boolean(enabled)}`, { method: "POST" }),
  triggerSampleFault: (faultType) =>
    request(`/targets/sample-fault/${encodeURIComponent(faultType)}`, { method: "POST" }),
  listIncidents: (params = {}) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== undefined && v !== "")
    ).toString();
    return request(`/incidents${qs ? `?${qs}` : ""}`);
  },
  getIncident: (id) => request(`/incidents/${encodeURIComponent(id)}`),
  getHistory: () => request("/incidents/history"),
  createIncident: (payload) =>
    request("/incidents", { method: "POST", body: JSON.stringify(payload) }),
  uploadIncident: (formData) =>
    request("/incidents/upload", { method: "POST", body: formData }),
  investigateIncident: (id) =>
    request(`/incidents/${encodeURIComponent(id)}/investigate`, { method: "POST" }),
  approveRemediation: (id, payload) =>
    request(`/incidents/${encodeURIComponent(id)}/approve`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  executeRemediation: (id, payload) =>
    request(`/incidents/${encodeURIComponent(id)}/execute`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  verifyRemediation: (id, payload) =>
    request(`/incidents/${encodeURIComponent(id)}/verify`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  submitPostmortem: (id, payload) =>
    request(`/incidents/${encodeURIComponent(id)}/postmortem`, {
      method: "POST",
      body: JSON.stringify(payload),
    }),
  getMemoryStatus: () => request("/memory/status"),
  initMemoryBank: () => request("/memory/init-bank", { method: "POST" }),
  syncPendingMemories: () => request("/memory/sync-pending", { method: "POST" }),
  recallMemory: (payload) =>
    request("/memory/recall", { method: "POST", body: JSON.stringify(payload) }),
  reflectMemory: (payload) =>
    request("/memory/reflect", { method: "POST", body: JSON.stringify(payload) }),
  listMemoryRecords: () => request("/memory/records"),
  resetWorkspace: () => request("/workspace/reset", { method: "POST" }),
};
