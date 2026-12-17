"""Incident intake, real log upload, investigation, allowlisted execution, live verification, and post-mortem routes."""

import json
import re
from typing import Any

from fastapi import APIRouter, File, Form, HTTPException, UploadFile

from agent.orchestrator import run_deterministic_analysis, run_full_investigation
from agent.response_planner import row_to_remediation
from analysis.log_parser import normalize_uploaded_logs
from analysis.severity import analyze_incident_logs
from backend.database import get_connection, record_audit, reset_all_tables, utc_now_iso
from backend.schemas import (
    ApprovalRequest,
    ExecuteActionRequest,
    IncidentCreateRequest,
    IncidentMetrics,
    PostMortemRequest,
    VerifyOutcomeRequest,
)
from execution.real_executor import (
    execute_real_remediation,
    process_approval,
    verify_real_remediation,
)
from learning.postmortem import _format_postmortem, submit_postmortem_and_learn
from memory.hindsight_client import reset_sre_bank

router = APIRouter(prefix="/api", tags=["incidents"])


def _next_incident_id(conn: Any) -> str:
    rows = conn.execute("SELECT id FROM incidents").fetchall()
    max_num = 100
    for row in rows:
        match = re.search(r"(\d+)$", row["id"])
        if match:
            max_num = max(max_num, int(match.group(1)))
    return f"INC-{max_num + 1}"


def _serialize_incident_summary(conn: Any, row: Any) -> dict[str, Any]:
    inc_id = row["id"]
    inv = conn.execute(
        "SELECT hindsight_status, hindsight_matches_json, ai_diagnosis_json, created_at FROM investigations WHERE incident_id = ? ORDER BY id DESC LIMIT 1",
        (inc_id,),
    ).fetchone()
    rems = conn.execute("SELECT status FROM remediations WHERE incident_id = ?", (inc_id,)).fetchall()
    pm = conn.execute(
        "SELECT outcome, hindsight_retained, runbook_used, recovery_time_minutes FROM postmortems WHERE incident_id = ?",
        (inc_id,),
    ).fetchone()

    diag_summary = None
    if inv:
        diag = json.loads(inv["ai_diagnosis_json"])
        diag_summary = {
            "confidence_level": diag.get("confidence_level"),
            "memory_assisted": diag.get("memory_assisted", False),
            "historical_matches": diag.get("historical_matches", []),
            "llm_provider": diag.get("llm_provider"),
            "fallback_used": diag.get("fallback_used", False),
            "hindsight_status": inv["hindsight_status"],
        }

    return {
        "id": inc_id,
        "target_id": row["target_id"],
        "title": row["title"],
        "service": row["service"],
        "environment": row["environment"],
        "description": row["description"],
        "category": row["category"],
        "severity": row["severity"],
        "severity_rationale": row["severity_rationale"],
        "symptoms": json.loads(row["symptoms_json"] or "[]"),
        "error_signatures": json.loads(row["error_signatures_json"] or "[]"),
        "metrics": json.loads(row["metrics_json"] or "{}"),
        "status": row["status"],
        "redacted_secret_count": row["redacted_secret_count"],
        "injection_detected": bool(row["injection_detected"]),
        "is_synthetic": bool(row["is_synthetic"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "resolved_at": row["resolved_at"],
        "investigation_summary": diag_summary,
        "pending_approvals": sum(1 for r in rems if r["status"] in ("Proposed", "Pending Approval")),
        "verified_remediations": sum(1 for r in rems if r["status"] == "Verified"),
        "postmortem_summary": dict(pm) if pm else None,
    }


def _create_incident_record(payload: IncidentCreateRequest, db_path: str | None = None) -> str:
    raw_logs = "\n".join(payload.logs) if isinstance(payload.logs, list) else payload.logs
    analysis = analyze_incident_logs(
        service=payload.service,
        description=payload.description,
        raw_logs=raw_logs,
        metrics=payload.metrics,
    )
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        inc_id = (payload.incident_id or "").strip() or _next_incident_id(conn)
        existing = conn.execute("SELECT id FROM incidents WHERE id = ?", (inc_id,)).fetchone()
        if existing:
            inc_id = _next_incident_id(conn)

        conn.execute(
            """
            INSERT INTO incidents (
                id, target_id, title, service, environment, description, raw_logs, sanitized_logs,
                redacted_secret_count, injection_detected, metrics_json, category, severity,
                severity_rationale, symptoms_json, error_signatures_json, status,
                is_synthetic, created_at, updated_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ANALYZED', ?, ?, ?)
            """,
            (
                inc_id,
                payload.target_id,
                payload.title.strip(),
                payload.service.strip(),
                payload.environment.strip(),
                payload.description.strip(),
                raw_logs,
                analysis.sanitized_logs,
                analysis.redacted_secret_count,
                1 if analysis.injection_detected else 0,
                payload.metrics.model_dump_json(),
                analysis.category,
                analysis.severity,
                analysis.severity_rationale,
                json.dumps(analysis.symptoms),
                json.dumps(analysis.error_signatures),
                1 if payload.is_synthetic else 0,
                now,
                now,
            ),
        )
        record_audit(
            conn,
            inc_id,
            "intake_gateway",
            "INCIDENT_CREATED",
            {
                "service": payload.service,
                "target_id": payload.target_id,
                "severity": analysis.severity,
                "category": analysis.category,
                "redacted_secrets": analysis.redacted_secret_count,
                "injection_detected": analysis.injection_detected,
            },
        )
    return inc_id


@router.post("/incidents")
async def create_incident(payload: IncidentCreateRequest) -> dict[str, Any]:
    inc_id = _create_incident_record(payload)
    investigation = None
    if payload.auto_investigate:
        investigation = await run_full_investigation(inc_id)
    return {
        "incident_id": inc_id,
        "incident": get_incident_detail(inc_id),
        "investigation": investigation,
    }


@router.post("/incidents/upload")
async def upload_incident_logs(
    title: str = Form(...),
    service: str = Form(...),
    environment: str = Form("production"),
    description: str = Form(...),
    incident_id: str | None = Form(None),
    cpu: float | None = Form(None),
    memory: float | None = Form(None),
    latency_ms: float | None = Form(None),
    error_rate_pct: float | None = Form(None),
    auto_investigate: bool = Form(True),
    file: UploadFile | None = File(None),
    logs_text: str = Form(""),
) -> dict[str, Any]:
    combined_lines: list[str] = []
    if logs_text.strip():
        combined_lines.extend(normalize_uploaded_logs(logs_text))
    if file is not None:
        raw_bytes = await file.read()
        decoded = raw_bytes.decode("utf-8", errors="replace")
        combined_lines.extend(normalize_uploaded_logs(decoded, file.filename or ""))

    payload = IncidentCreateRequest(
        incident_id=incident_id,
        title=title,
        service=service,
        environment=environment,
        description=description,
        logs=combined_lines,
        metrics=IncidentMetrics(
            cpu=cpu,
            memory=memory,
            latency_ms=latency_ms,
            error_rate_pct=error_rate_pct,
        ),
        is_synthetic=False,
        auto_investigate=auto_investigate,
    )
    return await create_incident(payload)


@router.get("/incidents")
def list_incidents(status: str | None = None, service: str | None = None, severity: str | None = None) -> dict[str, Any]:
    clauses: list[str] = []
    params: list[Any] = []
    if status:
        clauses.append("status = ?")
        params.append(status)
    if service:
        clauses.append("LOWER(service) = LOWER(?)")
        params.append(service)
    if severity:
        clauses.append("severity = ?")
        params.append(severity.upper())

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""
    with get_connection() as conn:
        rows = conn.execute(
            f"SELECT * FROM incidents {where_sql} ORDER BY created_at DESC",
            tuple(params),
        ).fetchall()
        items = [_serialize_incident_summary(conn, r) for r in rows]
    return {"incidents": items, "total": len(items)}


@router.get("/incidents/history")
def list_incident_history() -> dict[str, Any]:
    with get_connection() as conn:
        rows = conn.execute(
            """
            SELECT i.*, p.actual_root_cause, p.successful_remediation, p.failed_attempts_json,
                   p.runbook_used, p.runbook_version, p.recovery_time_minutes, p.outcome,
                   p.lessons_learned, p.verified_by, p.verified_at,
                   p.hindsight_retained, p.hindsight_document_id, p.hindsight_error,
                   COALESCE(m.recall_count, 0) AS recall_count, m.last_recalled_at
            FROM incidents i
            LEFT JOIN postmortems p ON p.incident_id = i.id
            LEFT JOIN memory_records m ON m.incident_id = i.id
            WHERE i.status IN ('RESOLVED', 'LEARNED') OR p.incident_id IS NOT NULL
            ORDER BY COALESCE(p.verified_at, i.updated_at) DESC
            """
        ).fetchall()
        history: list[dict[str, Any]] = []
        for r in rows:
            d = dict(r)
            d["symptoms"] = json.loads(d.pop("symptoms_json") or "[]")
            d["failed_attempts"] = json.loads(d.pop("failed_attempts_json") or "[]") if d.get("failed_attempts_json") else []
            d["hindsight_retained"] = bool(d.get("hindsight_retained"))
            history.append(d)
    return {"history": history, "total": len(history)}


@router.get("/incidents/{incident_id}")
def get_incident_detail(incident_id: str) -> dict[str, Any]:
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found")

        inv_row = conn.execute(
            "SELECT * FROM investigations WHERE incident_id = ? ORDER BY id DESC LIMIT 1",
            (incident_id,),
        ).fetchone()
        rem_rows = conn.execute(
            "SELECT * FROM remediations WHERE incident_id = ? ORDER BY rank ASC, created_at ASC",
            (incident_id,),
        ).fetchall()
        audit_rows = conn.execute(
            "SELECT * FROM audit_logs WHERE incident_id = ? ORDER BY id DESC",
            (incident_id,),
        ).fetchall()
        pm_row = conn.execute(
            "SELECT * FROM postmortems WHERE incident_id = ?",
            (incident_id,),
        ).fetchone()

    investigation = None
    if inv_row:
        investigation = {
            "id": inv_row["id"],
            "observed_facts": json.loads(inv_row["observed_facts_json"] or "[]"),
            "hindsight_matches": json.loads(inv_row["hindsight_matches_json"] or "[]"),
            "hindsight_reflect_summary": inv_row["hindsight_reflect_summary"],
            "hindsight_status": inv_row["hindsight_status"],
            "diagnosis": json.loads(inv_row["ai_diagnosis_json"]),
            "created_at": inv_row["created_at"],
        }

    return {
        "id": row["id"],
        "target_id": row["target_id"],
        "title": row["title"],
        "service": row["service"],
        "environment": row["environment"],
        "description": row["description"],
        "sanitized_logs": row["sanitized_logs"],
        "redacted_secret_count": row["redacted_secret_count"],
        "injection_detected": bool(row["injection_detected"]),
        "metrics": json.loads(row["metrics_json"] or "{}"),
        "category": row["category"],
        "severity": row["severity"],
        "severity_rationale": row["severity_rationale"],
        "symptoms": json.loads(row["symptoms_json"] or "[]"),
        "error_signatures": json.loads(row["error_signatures_json"] or "[]"),
        "status": row["status"],
        "is_synthetic": bool(row["is_synthetic"]),
        "created_at": row["created_at"],
        "updated_at": row["updated_at"],
        "resolved_at": row["resolved_at"],
        "investigation": investigation,
        "remediations": [row_to_remediation(r).model_dump() for r in rem_rows],
        "postmortem": _format_postmortem(dict(pm_row)) if pm_row else None,
        "audit_logs": [
            {
                "id": a["id"],
                "actor": a["actor"],
                "event_type": a["event_type"],
                "details": json.loads(a["details_json"] or "{}"),
                "created_at": a["created_at"],
            }
            for a in audit_rows
        ],
    }


@router.post("/incidents/{incident_id}/analyze")
def analyze_incident_endpoint(incident_id: str) -> dict[str, Any]:
    try:
        return run_deterministic_analysis(incident_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/incidents/{incident_id}/investigate")
async def investigate_incident_endpoint(incident_id: str) -> dict[str, Any]:
    try:
        return await run_full_investigation(incident_id)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/incidents/{incident_id}/recommendations")
def get_recommendations(incident_id: str) -> dict[str, Any]:
    with get_connection() as conn:
        inc = conn.execute("SELECT id FROM incidents WHERE id = ?", (incident_id,)).fetchone()
        if inc is None:
            raise HTTPException(status_code=404, detail=f"Incident {incident_id} not found")
        rem_rows = conn.execute(
            "SELECT * FROM remediations WHERE incident_id = ? ORDER BY rank ASC",
            (incident_id,),
        ).fetchall()
    return {
        "incident_id": incident_id,
        "remediations": [row_to_remediation(r).model_dump() for r in rem_rows],
    }


@router.post("/incidents/{incident_id}/approve")
def approve_remediation_endpoint(incident_id: str, req: ApprovalRequest) -> dict[str, Any]:
    try:
        rem = process_approval(incident_id, req)
        return {"remediation": rem.model_dump()}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/incidents/{incident_id}/execute")
async def execute_remediation_endpoint(incident_id: str, req: ExecuteActionRequest) -> dict[str, Any]:
    """Execute an approved, allowlisted real remediation action (HTTP 403 if unapproved or non-allowlisted)."""
    try:
        rem = await execute_real_remediation(incident_id, req)
        return {"remediation": rem.model_dump()}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PermissionError as exc:
        raise HTTPException(status_code=403, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/incidents/{incident_id}/verify")
async def verify_remediation_endpoint(incident_id: str, req: VerifyOutcomeRequest) -> dict[str, Any]:
    """Verify remediation outcome using a real live target HTTP probe (or manual confirmation)."""
    try:
        rem = await verify_real_remediation(incident_id, req)
        return {"remediation": rem.model_dump()}
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.post("/incidents/{incident_id}/postmortem")
async def postmortem_endpoint(incident_id: str, req: PostMortemRequest) -> dict[str, Any]:
    try:
        return await submit_postmortem_and_learn(incident_id, req)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.post("/workspace/reset")
async def reset_real_workspace(clear_hindsight: bool = False) -> dict[str, Any]:
    """Clear local SQLite incident records (and optionally Hindsight bank) while keeping monitored targets."""
    reset_all_tables()
    hs_reset = await reset_sre_bank() if clear_hindsight else {"ok": False, "skipped": True}
    return {
        "status": "reset_complete",
        "message": "Workflow history cleared while preserving monitored targets.",
        "hindsight_reset": hs_reset,
    }
