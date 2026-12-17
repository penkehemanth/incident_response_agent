"""Verified post-mortem retention into Hindsight with idempotency and safety guards."""

from dataclasses import dataclass
import hashlib
import json
import re
from typing import Any

from analysis.sanitizer import sanitize_untrusted_text
from backend.config import Settings, get_settings
from backend.database import get_connection, record_audit, utc_now_iso
from memory.hindsight_client import ensure_sre_bank, hindsight_session, is_hindsight_configured


@dataclass
class RetainOutcome:
    """Result of attempting to retain a verified incident post-mortem."""

    retained: bool
    duplicate_skipped: bool
    incident_id: str
    document_id: str
    mode: str  # "hindsight_cloud" | "hindsight_local" | "pending_sync" | "rejected"
    operation_id: str | None = None
    error: str | None = None


def _slug(value: str) -> str:
    return re.sub(r"[^a-z0-9\-]+", "-", value.lower()).strip("-") or "unknown"


def build_postmortem_memory_payload(
    incident: dict[str, Any],
    postmortem: dict[str, Any],
) -> tuple[str, dict[str, str], list[str], str]:
    """Format verified incident and post-mortem facts into a structured Hindsight memory."""
    incident_id = incident["id"]
    service = incident["service"]
    environment = incident.get("environment", "production")
    symptoms = incident.get("symptoms", [])
    if isinstance(symptoms, str):
        symptoms = json.loads(symptoms)
    error_sigs = incident.get("error_signatures", [])
    if isinstance(error_sigs, str):
        error_sigs = json.loads(error_sigs)

    sanitized_logs = sanitize_untrusted_text(incident.get("sanitized_logs") or incident.get("raw_logs") or "").sanitized_text
    log_excerpt = "\n".join(sanitized_logs.splitlines()[:6])

    resolution_steps = postmortem.get("resolution_steps", [])
    if isinstance(resolution_steps, str):
        resolution_steps = json.loads(resolution_steps)
    failed_attempts = postmortem.get("failed_attempts", [])
    if isinstance(failed_attempts, str):
        failed_attempts = json.loads(failed_attempts)

    root_cause_clean = sanitize_untrusted_text(postmortem["actual_root_cause"]).sanitized_text
    successful_clean = sanitize_untrusted_text(postmortem["successful_remediation"]).sanitized_text
    lessons_clean = sanitize_untrusted_text(postmortem["lessons_learned"]).sanitized_text

    content = "\n".join([
        f"VERIFIED PRODUCTION INCIDENT POST-MORTEM: {incident_id}",
        f"Incident ID: {incident_id}",
        f"Service: {service}",
        f"Environment: {environment}",
        f"Category: {incident.get('category', 'Unknown')}",
        f"Severity: {incident.get('severity', 'MEDIUM')}",
        f"Symptoms: {', '.join(symptoms) if symptoms else incident.get('description', '')}",
        f"Error Signatures: {', '.join(error_sigs) if error_sigs else 'None'}",
        f"Key Sanitized Log Excerpt: {log_excerpt or 'N/A'}",
        f"Verified Root Cause: {root_cause_clean}",
        f"Runbook Used: {postmortem['runbook_used']} ({postmortem.get('runbook_version', 'v1.0')})",
        f"Successful Resolution: {successful_clean}",
        f"Resolution Steps: {' -> '.join(resolution_steps) if resolution_steps else successful_clean}",
        f"Failed Attempts (DO NOT REPEAT): {', '.join(failed_attempts) if failed_attempts else 'None recorded'}",
        f"Outcome: {postmortem['outcome']}",
        f"Recovery Time Minutes: {postmortem['recovery_time_minutes']}",
        f"Recurred: {'Yes' if postmortem.get('recurred') else 'No'}",
        f"Lessons Learned: {lessons_clean}",
        f"Verified By: {postmortem['verified_by']} at {postmortem.get('verified_at', utc_now_iso())}",
    ])

    # All metadata values MUST be strings for hindsight_client 1.3.2
    metadata: dict[str, str] = {
        "incident_id": str(incident_id),
        "service": str(service),
        "environment": str(environment),
        "category": str(incident.get("category", "Unknown")),
        "severity": str(incident.get("severity", "MEDIUM")),
        "root_cause": root_cause_clean[:400],
        "runbook_id": str(postmortem["runbook_used"]),
        "runbook_version": str(postmortem.get("runbook_version", "v1.0")),
        "outcome": str(postmortem["outcome"]),
        "recovery_time_minutes": str(postmortem["recovery_time_minutes"]),
        "verified_by": str(postmortem["verified_by"]),
        "verified_status": "HUMAN_VERIFIED",
        "failed_attempts": " | ".join(failed_attempts)[:400],
    }

    tags = [
        f"incident:{_slug(incident_id)}",
        f"service:{_slug(service)}",
        f"env:{_slug(environment)}",
        f"outcome:{_slug(postmortem['outcome'])}",
        "verified:true",
    ]
    content_hash = hashlib.sha256(content.encode("utf-8")).hexdigest()
    return content, metadata, tags, content_hash


async def retain_verified_postmortem(
    incident: dict[str, Any],
    postmortem: dict[str, Any],
    *,
    force: bool = False,
    db_path: str | None = None,
    client_override: Any | None = None,
    settings: Settings | None = None,
) -> RetainOutcome:
    """Retain a human-verified post-mortem in Hindsight, blocking unverified or duplicate writes."""
    cfg = settings or get_settings()
    incident_id = incident["id"]
    document_id = f"postmortem-{incident_id}"

    # Hard rule: Never store unverified AI guesses as operational facts
    verified_by = (postmortem.get("verified_by") or "").strip()
    actual_root_cause = (postmortem.get("actual_root_cause") or "").strip()
    if not verified_by or not actual_root_cause:
        return RetainOutcome(
            retained=False,
            duplicate_skipped=False,
            incident_id=incident_id,
            document_id=document_id,
            mode="rejected",
            error="Cannot retain unverified hypothesis: verified_by and actual_root_cause are required.",
        )

    content, metadata, tags, content_hash = build_postmortem_memory_payload(incident, postmortem)

    # Idempotency check in local registry
    with get_connection(db_path) as conn:
        existing = conn.execute(
            "SELECT content_hash, retention_mode, hindsight_operation_id FROM memory_records WHERE incident_id = ?",
            (incident_id,),
        ).fetchone()
        if (
            not force
            and existing is not None
            and existing["content_hash"] == content_hash
            and existing["retention_mode"] in ("hindsight_cloud", "hindsight_local")
        ):
            return RetainOutcome(
                retained=True,
                duplicate_skipped=True,
                incident_id=incident_id,
                document_id=document_id,
                mode=existing["retention_mode"],
                operation_id=existing["hindsight_operation_id"],
            )

    if client_override is None:
        ok, reason = is_hindsight_configured(cfg)
        if not ok:
            _persist_memory_status(
                db_path=db_path,
                incident=incident,
                postmortem=postmortem,
                document_id=document_id,
                content_hash=content_hash,
                bank_id=cfg.hindsight_bank_id,
                retention_mode="pending_sync",
                operation_id=None,
                error=reason,
            )
            return RetainOutcome(
                retained=False,
                duplicate_skipped=False,
                incident_id=incident_id,
                document_id=document_id,
                mode="pending_sync",
                error=reason,
            )

    try:
        if client_override is None:
            await ensure_sre_bank(settings=cfg)

        async with hindsight_session(client_override, cfg) as client:
            resp = await client.aretain(
                bank_id=cfg.hindsight_bank_id,
                content=content,
                timestamp=postmortem.get("verified_at") or utc_now_iso(),
                context=f"Verified post-mortem for {incident['service']} ({incident_id})",
                document_id=document_id,
                metadata=metadata,
                tags=tags,
                update_mode="replace",
            )
            op_id = getattr(resp, "operation_id", None)
            mode = "hindsight_local" if cfg.hindsight_is_local else "hindsight_cloud"

        _persist_memory_status(
            db_path=db_path,
            incident=incident,
            postmortem=postmortem,
            document_id=document_id,
            content_hash=content_hash,
            bank_id=cfg.hindsight_bank_id,
            retention_mode=mode,
            operation_id=op_id,
            error=None,
        )
        return RetainOutcome(
            retained=True,
            duplicate_skipped=False,
            incident_id=incident_id,
            document_id=document_id,
            mode=mode,
            operation_id=op_id,
        )
    except Exception as exc:
        err_msg = f"{type(exc).__name__}: {exc}"
        _persist_memory_status(
            db_path=db_path,
            incident=incident,
            postmortem=postmortem,
            document_id=document_id,
            content_hash=content_hash,
            bank_id=cfg.hindsight_bank_id,
            retention_mode="pending_sync",
            operation_id=None,
            error=err_msg,
        )
        return RetainOutcome(
            retained=False,
            duplicate_skipped=False,
            incident_id=incident_id,
            document_id=document_id,
            mode="pending_sync",
            error=err_msg,
        )


def _persist_memory_status(
    *,
    db_path: str | None,
    incident: dict[str, Any],
    postmortem: dict[str, Any],
    document_id: str,
    content_hash: str,
    bank_id: str,
    retention_mode: str,
    operation_id: str | None,
    error: str | None,
) -> None:
    now = utc_now_iso()
    retained_flag = 1 if retention_mode in ("hindsight_cloud", "hindsight_local") else 0
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO memory_records (
                incident_id, document_id, content_hash, bank_id, service, environment,
                root_cause, runbook_id, outcome, recall_count, last_recalled_at,
                retained_at, hindsight_operation_id, retention_mode
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 0, NULL, ?, ?, ?)
            ON CONFLICT(incident_id) DO UPDATE SET
                document_id=excluded.document_id,
                content_hash=excluded.content_hash,
                bank_id=excluded.bank_id,
                root_cause=excluded.root_cause,
                runbook_id=excluded.runbook_id,
                outcome=excluded.outcome,
                retained_at=excluded.retained_at,
                hindsight_operation_id=excluded.hindsight_operation_id,
                retention_mode=excluded.retention_mode
            """,
            (
                incident["id"],
                document_id,
                content_hash,
                bank_id,
                incident["service"],
                incident.get("environment", "production"),
                postmortem["actual_root_cause"],
                postmortem["runbook_used"],
                postmortem["outcome"],
                now,
                operation_id,
                retention_mode,
            ),
        )
        conn.execute(
            """
            UPDATE postmortems
            SET hindsight_retained = ?,
                hindsight_document_id = ?,
                hindsight_retained_at = ?,
                hindsight_error = ?
            WHERE incident_id = ?
            """,
            (
                retained_flag,
                document_id,
                now if retained_flag else None,
                error,
                incident["id"],
            ),
        )
        record_audit(
            conn,
            incident["id"],
            "hindsight_memory",
            "HINDSIGHT_RETAIN_SUCCESS" if retained_flag else "HINDSIGHT_RETAIN_DEFERRED",
            {
                "document_id": document_id,
                "mode": retention_mode,
                "operation_id": operation_id,
                "error": error,
            },
        )
