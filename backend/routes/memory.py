"""Hindsight memory bank inspection, retain-test, recall, reflect, and sync routes."""

from dataclasses import asdict
import json
from typing import Any

from fastapi import APIRouter, Query

from backend.config import get_settings
from backend.database import get_connection, utc_now_iso
from backend.schemas import MemoryQueryRequest, RetainTestRequest
from learning.postmortem import sync_pending_postmortems
from memory.hindsight_client import check_hindsight_health, ensure_sre_bank, hindsight_session, is_hindsight_configured
from memory.recall import recall_similar_incidents
from memory.reflect import reflect_on_incident
from memory.retain import retain_verified_postmortem

router = APIRouter(prefix="/api/memory", tags=["hindsight-memory"])


@router.get("/status")
async def memory_status() -> dict[str, Any]:
    """Check Hindsight connectivity and local retention queue telemetry."""
    status = await check_hindsight_health()
    with get_connection() as conn:
        total_records = conn.execute("SELECT COUNT(*) AS cnt FROM memory_records").fetchone()["cnt"]
        retained_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM memory_records WHERE retention_mode IN ('hindsight_cloud', 'hindsight_local')"
        ).fetchone()["cnt"]
        pending_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM memory_records WHERE retention_mode = 'pending_sync'"
        ).fetchone()["cnt"]
        total_recalls = conn.execute("SELECT COALESCE(SUM(recall_count), 0) AS total FROM memory_records").fetchone()["total"]

    return {
        "hindsight": asdict(status),
        "telemetry": {
            "total_verified_memories": total_records,
            "retained_in_hindsight": retained_count,
            "pending_sync": pending_count,
            "total_recall_hits": total_recalls,
        },
    }


@router.post("/init-bank")
async def init_memory_bank() -> dict[str, Any]:
    """Create or verify the configured Hindsight SRE memory bank."""
    return await ensure_sre_bank()


@router.post("/retain-test")
async def test_retain_memory(req: RetainTestRequest) -> dict[str, Any]:
    """Explicitly test retaining a verified incident record into Hindsight."""
    now = utc_now_iso()
    incident = {
        "id": req.incident_id,
        "service": req.service,
        "environment": req.environment,
        "category": "Test",
        "severity": "HIGH",
        "description": ", ".join(req.symptoms),
        "sanitized_logs": f"Symptoms: {', '.join(req.symptoms)}",
        "symptoms": req.symptoms,
        "error_signatures": [],
    }
    postmortem = {
        "actual_root_cause": req.root_cause,
        "resolution_steps": [req.resolution],
        "successful_remediation": req.resolution,
        "failed_attempts": req.failed_attempts,
        "runbook_used": req.runbook,
        "runbook_version": "v1.0",
        "recovery_time_minutes": req.recovery_time_minutes,
        "outcome": req.outcome,
        "recurred": False,
        "lessons_learned": req.lessons_learned or "Verified via Hindsight retain connectivity test.",
        "verified_by": "IncidentIQ Connectivity Test",
        "verified_at": now,
    }
    # Ensure parent incident/postmortem rows exist if retaining standalone test
    with get_connection() as conn:
        exists = conn.execute("SELECT id FROM incidents WHERE id = ?", (req.incident_id,)).fetchone()
        if not exists:
            conn.execute(
                """
                INSERT INTO incidents (
                    id, title, service, environment, description, raw_logs, sanitized_logs,
                    category, severity, severity_rationale, symptoms_json, status, is_synthetic,
                    created_at, updated_at, resolved_at
                )
                VALUES (?, ?, ?, ?, ?, '', '', 'Database', 'HIGH', 'Retain test', '[]', 'LEARNED', 1, ?, ?, ?)
                """,
                (req.incident_id, f"Test memory {req.incident_id}", req.service, req.environment, req.root_cause, now, now, now),
            )
            conn.execute(
                """
                INSERT OR IGNORE INTO postmortems (
                    incident_id, actual_root_cause, ai_hypothesis_matched, investigation_performed,
                    resolution_steps_json, successful_remediation, failed_attempts_json, runbook_used,
                    runbook_version, recovery_time_minutes, outcome, recurred, engineer_feedback,
                    lessons_learned, verified_by, verified_at
                )
                VALUES (?, ?, 1, 'Retain test', '[]', ?, '[]', ?, 'v1.0', ?, ?, 0, '', ?, 'Test', ?)
                """,
                (
                    req.incident_id,
                    req.root_cause,
                    req.resolution,
                    req.runbook,
                    req.recovery_time_minutes,
                    req.outcome,
                    postmortem["lessons_learned"],
                    now,
                ),
            )

    out = await retain_verified_postmortem(incident=incident, postmortem=postmortem, force=True)
    return {
        "retained": out.retained,
        "incident_id": out.incident_id,
        "document_id": out.document_id,
        "mode": out.mode,
        "operation_id": out.operation_id,
        "error": out.error,
    }


@router.post("/sync-pending")
async def sync_pending() -> dict[str, Any]:
    """Retry retaining all verified post-mortems currently in pending_sync."""
    return await sync_pending_postmortems()


@router.get("/recall")
async def recall_get(query: str = Query(..., min_length=2), budget: str = Query("high")) -> dict[str, Any]:
    """Recall relevant historical incidents from Hindsight via GET."""
    out = await recall_similar_incidents(query, budget=budget)
    return {
        "status": out.status,
        "query": out.query_used,
        "matches": [m.model_dump() for m in out.matches],
        "error": out.error,
    }


@router.post("/recall")
async def recall_post(req: MemoryQueryRequest) -> dict[str, Any]:
    """Recall relevant historical incidents from Hindsight via POST."""
    q = f"Service: {req.service}\n{req.query}" if req.service else req.query
    out = await recall_similar_incidents(q, budget=req.budget)
    return {
        "status": out.status,
        "query": out.query_used,
        "matches": [m.model_dump() for m in out.matches],
        "error": out.error,
    }


@router.post("/reflect")
async def reflect_post(req: MemoryQueryRequest) -> dict[str, Any]:
    """Synthesize cross-incident operational learnings using Hindsight Reflect."""
    q = f"Service: {req.service}\n{req.query}" if req.service else req.query
    out = await reflect_on_incident(q, budget=req.budget)
    return {
        "status": out.status,
        "summary": out.summary,
        "error": out.error,
    }


@router.get("/records")
async def list_memory_records() -> dict[str, Any]:
    """List retained memory registry rows alongside live Hindsight bank memory units if connected."""
    cfg = get_settings()
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT m.*, p.successful_remediation, p.failed_attempts_json, p.lessons_learned,
                   p.recovery_time_minutes, p.verified_by, p.verified_at
            FROM memory_records m
            LEFT JOIN postmortems p ON p.incident_id = m.incident_id
            ORDER BY m.retained_at DESC
            """
        ).fetchall()
        records = []
        for r in rows:
            d = dict(r)
            d["failed_attempts"] = json.loads(d.pop("failed_attempts_json") or "[]") if d.get("failed_attempts_json") else []
            records.append(d)

    live_memories: list[dict[str, Any]] = []
    live_error: str | None = None
    ok, reason = is_hindsight_configured(cfg)
    if ok:
        try:
            async with hindsight_session(settings=cfg) as client:
                resp = await client.alist_memories(bank_id=cfg.hindsight_bank_id, limit=50)
                items = getattr(resp, "items", None) or getattr(resp, "memories", None) or []
                for item in items:
                    live_memories.append({
                        "id": str(getattr(item, "id", "")),
                        "text": str(getattr(item, "text", "")),
                        "type": str(getattr(item, "type", "")),
                        "document_id": getattr(item, "document_id", None),
                        "created_at": str(getattr(item, "created_at", "") or ""),
                    })
        except Exception as exc:
            live_error = f"{type(exc).__name__}: {exc}"
    else:
        live_error = reason

    return {
        "records": records,
        "live_hindsight_memories": live_memories,
        "live_hindsight_error": live_error,
    }
