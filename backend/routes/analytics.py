"""Learning analytics and operational effectiveness metrics routes for IncidentIQ Real."""

import json
from typing import Any

from fastapi import APIRouter

from backend.database import get_connection

router = APIRouter(prefix="/api", tags=["analytics"])


@router.get("/analytics")
def get_analytics() -> dict[str, Any]:
    """Compute live operational, remediation, and Hindsight memory learning metrics."""
    with get_connection() as conn:
        incidents = [dict(r) for r in conn.execute("SELECT * FROM incidents").fetchall()]
        investigations = [dict(r) for r in conn.execute("SELECT * FROM investigations").fetchall()]
        remediations = [dict(r) for r in conn.execute("SELECT * FROM remediations").fetchall()]
        postmortems = [dict(r) for r in conn.execute("SELECT * FROM postmortems").fetchall()]
        memories = [dict(r) for r in conn.execute("SELECT * FROM memory_records").fetchall()]
        targets = [dict(r) for r in conn.execute("SELECT * FROM monitored_targets").fetchall()]

    total_incidents = len(incidents)
    active_statuses = {"OPEN", "ANALYZED", "INVESTIGATED", "PENDING_APPROVAL", "APPROVED", "SIMULATED", "EXECUTED"}
    active_incidents = sum(1 for i in incidents if i["status"] in active_statuses)
    critical_active = sum(1 for i in incidents if i["status"] in active_statuses and i["severity"] == "CRITICAL")
    resolved_incidents = sum(1 for i in incidents if i["status"] in ("RESOLVED", "LEARNED"))
    learned_incidents = len(postmortems)
    pending_approvals = sum(1 for r in remediations if r["status"] in ("Proposed", "Pending Approval"))

    memory_assisted_count = 0
    for inv in investigations:
        diag = json.loads(inv["ai_diagnosis_json"])
        if diag.get("memory_assisted"):
            memory_assisted_count += 1

    retained_count = sum(1 for m in memories if m["retention_mode"] in ("hindsight_cloud", "hindsight_local"))
    total_recall_hits = sum(int(m["recall_count"] or 0) for m in memories)

    service_counts: dict[str, int] = {}
    severity_counts: dict[str, int] = {"CRITICAL": 0, "HIGH": 0, "MEDIUM": 0, "LOW": 0}
    for inc in incidents:
        service_counts[inc["service"]] = service_counts.get(inc["service"], 0) + 1
        sev = inc["severity"]
        severity_counts[sev] = severity_counts.get(sev, 0) + 1

    runbook_stats: dict[str, dict[str, Any]] = {}
    for pm in postmortems:
        rb = pm["runbook_used"]
        entry = runbook_stats.setdefault(rb, {"runbook": rb, "successes": 0, "failures": 0, "avg_recovery_min": []})
        if pm["outcome"] == "RESOLVED":
            entry["successes"] += 1
        else:
            entry["failures"] += 1
        entry["avg_recovery_min"].append(pm["recovery_time_minutes"])

    runbook_summary = [
        {
            "runbook": k,
            "successes": v["successes"],
            "failures": v["failures"],
            "avg_recovery_minutes": round(sum(v["avg_recovery_min"]) / len(v["avg_recovery_min"]), 1)
            if v["avg_recovery_min"]
            else None,
        }
        for k, v in runbook_stats.items()
    ]

    rem_outcomes: dict[str, int] = {}
    for rem in remediations:
        rem_outcomes[rem["status"]] = rem_outcomes.get(rem["status"], 0) + 1

    avg_recovery_minutes = (
        round(sum(p["recovery_time_minutes"] for p in postmortems) / len(postmortems), 1)
        if postmortems
        else None
    )

    return {
        "kpis": {
            "total_incidents": total_incidents,
            "active_incidents": active_incidents,
            "critical_active": critical_active,
            "pending_approvals": pending_approvals,
            "resolved_incidents": resolved_incidents,
            "learned_incidents": learned_incidents,
            "retained_in_hindsight": retained_count,
            "total_recall_hits": total_recall_hits,
            "memory_assisted_investigations": memory_assisted_count,
            "total_investigations": len(investigations),
            "avg_recovery_minutes": avg_recovery_minutes,
            "targets_up": sum(1 for t in targets if t["last_status"] == "UP"),
            "targets_down": sum(1 for t in targets if t["last_status"] in ("DOWN", "DEGRADED")),
        },
        "by_service": [{"service": k, "count": v} for k, v in sorted(service_counts.items(), key=lambda x: -x[1])],
        "by_severity": [{"severity": k, "count": v} for k, v in severity_counts.items()],
        "remediation_statuses": [{"status": k, "count": v} for k, v in rem_outcomes.items()],
        "runbook_effectiveness": runbook_summary,
        "recent_learnings": [
            {
                "incident_id": pm["incident_id"],
                "root_cause": pm["actual_root_cause"],
                "runbook_used": pm["runbook_used"],
                "outcome": pm["outcome"],
                "recovery_time_minutes": pm["recovery_time_minutes"],
                "hindsight_retained": bool(pm["hindsight_retained"]),
                "verified_at": pm["verified_at"],
            }
            for pm in sorted(postmortems, key=lambda x: x["verified_at"], reverse=True)[:8]
        ],
    }
