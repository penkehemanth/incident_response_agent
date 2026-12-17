"""Post-mortem verification workflow that feeds confirmed learnings into Hindsight."""

import json
from typing import Any

from backend.config import Settings
from backend.database import get_connection, record_audit, utc_now_iso
from backend.schemas import PostMortemRequest
from memory.retain import retain_verified_postmortem


async def submit_postmortem_and_learn(
    incident_id: str,
    req: PostMortemRequest,
    *,
    db_path: str | None = None,
    settings: Settings | None = None,
    hindsight_client_override: Any | None = None,
) -> dict[str, Any]:
    """Save an engineer-verified post-mortem and retain it into Hindsight memory."""
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        inc_row = conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
        if inc_row is None:
            raise KeyError(f"Incident {incident_id} not found")
        incident = dict(inc_row)

        # Automatically include any remediations marked Failed for this incident
        failed_rows = conn.execute(
            "SELECT runbook_id, action_title FROM remediations WHERE incident_id = ? AND status IN ('Failed', 'Rejected')",
            (incident_id,),
        ).fetchall()
        merged_failed = list(dict.fromkeys(
            [f.strip() for f in req.failed_attempts if f.strip()]
            + [f"{r['runbook_id']}: {r['action_title']}" for r in failed_rows if r["action_title"]]
        ))

        conn.execute(
            """
            INSERT INTO postmortems (
                incident_id, actual_root_cause, ai_hypothesis_matched, investigation_performed,
                resolution_steps_json, successful_remediation, failed_attempts_json,
                runbook_used, runbook_version, recovery_time_minutes, outcome, recurred,
                engineer_feedback, lessons_learned, verified_by, verified_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(incident_id) DO UPDATE SET
                actual_root_cause=excluded.actual_root_cause,
                ai_hypothesis_matched=excluded.ai_hypothesis_matched,
                investigation_performed=excluded.investigation_performed,
                resolution_steps_json=excluded.resolution_steps_json,
                successful_remediation=excluded.successful_remediation,
                failed_attempts_json=excluded.failed_attempts_json,
                runbook_used=excluded.runbook_used,
                runbook_version=excluded.runbook_version,
                recovery_time_minutes=excluded.recovery_time_minutes,
                outcome=excluded.outcome,
                recurred=excluded.recurred,
                engineer_feedback=excluded.engineer_feedback,
                lessons_learned=excluded.lessons_learned,
                verified_by=excluded.verified_by,
                verified_at=excluded.verified_at
            """,
            (
                incident_id,
                req.actual_root_cause.strip(),
                1 if req.ai_hypothesis_matched else 0,
                req.investigation_performed.strip(),
                json.dumps(req.resolution_steps or [req.successful_remediation.strip()]),
                req.successful_remediation.strip(),
                json.dumps(merged_failed),
                req.runbook_used.strip(),
                req.runbook_version.strip(),
                req.recovery_time_minutes,
                req.outcome,
                1 if req.recurred else 0,
                req.engineer_feedback.strip(),
                req.lessons_learned.strip(),
                req.verified_by.strip(),
                now,
            ),
        )

        # Mark incident resolved if outcome is RESOLVED and resolved_at not yet set
        if req.outcome == "RESOLVED":
            conn.execute(
                """
                UPDATE incidents
                SET status = 'LEARNED',
                    resolved_at = COALESCE(resolved_at, ?),
                    updated_at = ?
                WHERE id = ?
                """,
                (now, now, incident_id),
            )
        else:
            conn.execute(
                "UPDATE incidents SET updated_at = ? WHERE id = ?",
                (now, incident_id),
            )

        record_audit(
            conn,
            incident_id,
            req.verified_by.strip(),
            "POSTMORTEM_VERIFIED",
            {
                "actual_root_cause": req.actual_root_cause.strip(),
                "runbook_used": req.runbook_used.strip(),
                "outcome": req.outcome,
                "recovery_time_minutes": req.recovery_time_minutes,
                "failed_attempts_count": len(merged_failed),
            },
        )

        pm_row = conn.execute("SELECT * FROM postmortems WHERE incident_id = ?", (incident_id,)).fetchone()
        postmortem_dict = dict(pm_row)

    # Parse JSON fields for retain helper
    incident["symptoms"] = json.loads(incident.get("symptoms_json") or "[]")
    incident["error_signatures"] = json.loads(incident.get("error_signatures_json") or "[]")
    postmortem_dict["resolution_steps"] = json.loads(postmortem_dict.get("resolution_steps_json") or "[]")
    postmortem_dict["failed_attempts"] = json.loads(postmortem_dict.get("failed_attempts_json") or "[]")

    retain_result = await retain_verified_postmortem(
        incident=incident,
        postmortem=postmortem_dict,
        db_path=db_path,
        client_override=hindsight_client_override,
        settings=settings,
    )

    with get_connection(db_path) as conn:
        pm_updated = dict(conn.execute("SELECT * FROM postmortems WHERE incident_id = ?", (incident_id,)).fetchone())

    return {
        "incident_id": incident_id,
        "postmortem": _format_postmortem(pm_updated),
        "hindsight_retain": {
            "retained": retain_result.retained,
            "duplicate_skipped": retain_result.duplicate_skipped,
            "document_id": retain_result.document_id,
            "mode": retain_result.mode,
            "operation_id": retain_result.operation_id,
            "error": retain_result.error,
        },
    }


def _format_postmortem(row: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": row["id"],
        "incident_id": row["incident_id"],
        "actual_root_cause": row["actual_root_cause"],
        "ai_hypothesis_matched": bool(row["ai_hypothesis_matched"]),
        "investigation_performed": row["investigation_performed"],
        "resolution_steps": json.loads(row.get("resolution_steps_json") or "[]"),
        "successful_remediation": row["successful_remediation"],
        "failed_attempts": json.loads(row.get("failed_attempts_json") or "[]"),
        "runbook_used": row["runbook_used"],
        "runbook_version": row["runbook_version"],
        "recovery_time_minutes": row["recovery_time_minutes"],
        "outcome": row["outcome"],
        "recurred": bool(row["recurred"]),
        "engineer_feedback": row["engineer_feedback"],
        "lessons_learned": row["lessons_learned"],
        "verified_by": row["verified_by"],
        "verified_at": row["verified_at"],
        "hindsight_retained": bool(row["hindsight_retained"]),
        "hindsight_document_id": row["hindsight_document_id"],
        "hindsight_retained_at": row["hindsight_retained_at"],
        "hindsight_error": row["hindsight_error"],
    }


async def sync_pending_postmortems(
    *,
    db_path: str | None = None,
    settings: Settings | None = None,
    hindsight_client_override: Any | None = None,
) -> dict[str, Any]:
    """Retry Hindsight retention for any verified post-mortems in pending_sync state."""
    with get_connection(db_path) as conn:
        pending_rows = conn.execute(
            """
            SELECT p.*, i.service, i.environment, i.category, i.severity, i.description,
                   i.raw_logs, i.sanitized_logs, i.symptoms_json, i.error_signatures_json
            FROM postmortems p
            JOIN incidents i ON i.id = p.incident_id
            WHERE p.hindsight_retained = 0
            ORDER BY p.verified_at ASC
            """
        ).fetchall()

    results: list[dict[str, Any]] = []
    synced_count = 0
    for row in pending_rows:
        r = dict(row)
        incident = {
            "id": r["incident_id"],
            "service": r["service"],
            "environment": r["environment"],
            "category": r["category"],
            "severity": r["severity"],
            "description": r["description"],
            "raw_logs": r["raw_logs"],
            "sanitized_logs": r["sanitized_logs"],
            "symptoms": json.loads(r["symptoms_json"] or "[]"),
            "error_signatures": json.loads(r["error_signatures_json"] or "[]"),
        }
        postmortem = {
            "actual_root_cause": r["actual_root_cause"],
            "resolution_steps": json.loads(r["resolution_steps_json"] or "[]"),
            "successful_remediation": r["successful_remediation"],
            "failed_attempts": json.loads(r["failed_attempts_json"] or "[]"),
            "runbook_used": r["runbook_used"],
            "runbook_version": r["runbook_version"],
            "recovery_time_minutes": r["recovery_time_minutes"],
            "outcome": r["outcome"],
            "recurred": bool(r["recurred"]),
            "lessons_learned": r["lessons_learned"],
            "verified_by": r["verified_by"],
            "verified_at": r["verified_at"],
        }
        out = await retain_verified_postmortem(
            incident=incident,
            postmortem=postmortem,
            force=True,
            db_path=db_path,
            client_override=hindsight_client_override,
            settings=settings,
        )
        if out.retained:
            synced_count += 1
        results.append({
            "incident_id": out.incident_id,
            "retained": out.retained,
            "mode": out.mode,
            "error": out.error,
        })

    return {
        "attempted": len(pending_rows),
        "synced": synced_count,
        "details": results,
    }
