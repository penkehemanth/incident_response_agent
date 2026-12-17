"""Allowlisted real HTTP/log remediation executor and live target health verifier."""

from datetime import datetime, timezone
import json
from pathlib import Path
import shutil
from typing import Any
from urllib.parse import urlparse

import httpx

from agent.response_planner import row_to_remediation
from backend.config import BASE_DIR, Settings, get_settings
from backend.database import get_connection, record_audit, utc_now_iso
from backend.schemas import (
    ApprovalRequest,
    ExecuteActionRequest,
    RemediationRecord,
    VerifyOutcomeRequest,
)
from monitor.watcher import probe_target_http, serialize_target


def _validate_allowlisted_webhook(url: str, settings: Settings) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc or not parsed.hostname:
        raise ValueError("Webhook URL must be valid http:// or https://")
    host = parsed.hostname.lower()
    if host not in settings.allowlisted_hosts_set:
        raise PermissionError(
            f"Blocked non-allowlisted webhook host '{host}'. Allowed hosts: {sorted(settings.allowlisted_hosts_set)}"
        )
    return url.strip()


def _rotate_log_safely(log_file_path: str, settings: Settings) -> dict[str, Any]:
    raw = Path(log_file_path.strip())
    resolved = (BASE_DIR / raw).resolve() if not raw.is_absolute() else raw.resolve()
    if not any(resolved == d or d in resolved.parents for d in settings.allowed_log_dir_paths):
        raise PermissionError(f"Log file '{log_file_path}' is outside ALLOWED_LOG_DIRS")
    if not resolved.exists():
        return {"rotated": False, "reason": "Log file not found"}
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    archive = resolved.with_name(f"{resolved.stem}.{stamp}{resolved.suffix}")
    shutil.copy2(resolved, archive)
    resolved.write_text("", encoding="utf-8")
    return {"rotated": True, "archived_to": str(archive), "cleared_active_log": str(resolved)}


def process_approval(
    incident_id: str,
    req: ApprovalRequest,
    *,
    db_path: str | None = None,
) -> RemediationRecord:
    """Record explicit human engineer approval or rejection."""
    if req.decision == "REJECT" and not req.reason.strip():
        raise ValueError("A rejection reason is required when rejecting a remediation.")

    now = utc_now_iso()
    with get_connection(db_path) as conn:
        row = conn.execute(
            "SELECT * FROM remediations WHERE id = ? AND incident_id = ?",
            (req.remediation_id, incident_id),
        ).fetchone()
        if row is None:
            raise KeyError(f"Remediation {req.remediation_id} for {incident_id} not found")
        if row["status"] in ("Verified", "Executed"):
            raise ValueError(f"Remediation {req.remediation_id} is already in state '{row['status']}'.")

        if req.decision == "APPROVE":
            conn.execute(
                """
                UPDATE remediations
                SET status = 'Approved', approved_by = ?, approved_at = ?, rejection_reason = NULL, updated_at = ?
                WHERE id = ?
                """,
                (req.actor.strip(), now, now, req.remediation_id),
            )
            conn.execute("UPDATE incidents SET status = 'APPROVED', updated_at = ? WHERE id = ?", (now, incident_id))
            record_audit(
                conn,
                incident_id,
                req.actor.strip(),
                "REMEDIATION_APPROVED",
                {"remediation_id": req.remediation_id, "runbook_id": row["runbook_id"]},
            )
        else:
            conn.execute(
                """
                UPDATE remediations
                SET status = 'Rejected', approved_by = ?, approved_at = ?, rejection_reason = ?, updated_at = ?
                WHERE id = ?
                """,
                (req.actor.strip(), now, req.reason.strip(), now, req.remediation_id),
            )
            record_audit(
                conn,
                incident_id,
                req.actor.strip(),
                "REMEDIATION_REJECTED",
                {"remediation_id": req.remediation_id, "runbook_id": row["runbook_id"], "reason": req.reason.strip()},
            )

        updated = conn.execute("SELECT * FROM remediations WHERE id = ?", (req.remediation_id,)).fetchone()
        return row_to_remediation(updated)


async def execute_real_remediation(
    incident_id: str,
    req: ExecuteActionRequest,
    *,
    db_path: str | None = None,
    settings: Settings | None = None,
) -> RemediationRecord:
    """Execute an approved, allowlisted real remediation webhook/probe or safe log rotation."""
    cfg = settings or get_settings()
    now = utc_now_iso()

    with get_connection(db_path) as conn:
        rem_row = conn.execute(
            "SELECT * FROM remediations WHERE id = ? AND incident_id = ?",
            (req.remediation_id, incident_id),
        ).fetchone()
        if rem_row is None:
            raise KeyError(f"Remediation {req.remediation_id} for {incident_id} not found")

        if rem_row["status"] != "Approved":
            record_audit(
                conn,
                incident_id,
                req.actor.strip(),
                "UNAUTHORIZED_EXECUTION_BLOCKED",
                {"remediation_id": req.remediation_id, "current_status": rem_row["status"]},
            )
            raise PermissionError(
                f"Execution blocked: remediation {req.remediation_id} has status '{rem_row['status']}', not 'Approved'."
            )

        inc_row = conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
        target_row = None
        if inc_row and inc_row["target_id"]:
            target_row = conn.execute(
                "SELECT * FROM monitored_targets WHERE id = ?", (inc_row["target_id"],)
            ).fetchone()

    target = serialize_target(target_row) if target_row else None
    pre_probe = await probe_target_http(target["health_url"]) if target else None

    # Determine allowlisted webhook URL
    remediation_map = (target or {}).get("remediation_map", {})
    webhook_url = (
        (req.custom_webhook_url or "").strip()
        or remediation_map.get(rem_row["simulation_key"], "")
        or remediation_map.get(rem_row["runbook_id"], "")
    )

    steps_executed: list[str] = []
    action_type = "REAL_HTTP_DIAGNOSTIC"
    action_response: Any = None
    action_status = "SUCCESS"

    if webhook_url:
        safe_url = _validate_allowlisted_webhook(webhook_url, cfg)
        action_type = "REAL_ALLOWLISTED_WEBHOOK"
        try:
            async with httpx.AsyncClient(timeout=8.0) as client:
                if rem_row["simulation_key"] == "simulate_diagnostic_health_check" or safe_url.rstrip("/").endswith("/health"):
                    resp = await client.get(safe_url)
                else:
                    resp = await client.post(safe_url, json={"incident_id": incident_id, "actor": req.actor})
            try:
                action_response = resp.json()
            except Exception:
                action_response = resp.text[:300]
            steps_executed.append(f"[REAL HTTP] Called {safe_url} -> HTTP {resp.status_code}")
            if resp.status_code >= 400:
                action_status = "FAILED"
        except Exception as exc:
            action_status = "FAILED"
            action_response = f"{type(exc).__name__}: {exc}"
            steps_executed.append(f"[REAL HTTP ERROR] {safe_url} -> {action_response}")
    elif target:
        steps_executed.append(
            f"[REAL PROBE] Target {target['health_url']} inspected (no automated remediation webhook mapped for external target)"
        )
    else:
        steps_executed.append("[MANUAL VERIFICATION MODE] No live target URL bound; awaiting operator confirmation")

    if req.rotate_log_if_applicable and target and target.get("log_file_path"):
        rot = _rotate_log_safely(target["log_file_path"], cfg)
        steps_executed.append(f"[REAL LOG ROTATION] {json.dumps(rot)}")

    post_probe = await probe_target_http(target["health_url"]) if target else None

    exec_result = {
        "mode": action_type,
        "action": webhook_url or rem_row["simulation_key"],
        "runbook_id": rem_row["runbook_id"],
        "executed_by": req.actor.strip(),
        "executed_at": now,
        "status": action_status,
        "webhook_response": action_response,
        "steps_executed": steps_executed,
        "pre_metrics": {
            "status": pre_probe["status"],
            "http_code": pre_probe["http_code"],
            "latency_ms": pre_probe["latency_ms"],
        } if pre_probe else {"note": "Manual incident (no target URL)"},
        "post_metrics": {
            "status": post_probe["status"],
            "http_code": post_probe["http_code"],
            "latency_ms": post_probe["latency_ms"],
        } if post_probe else {"note": "Manual incident (no target URL)"},
        "health_check": (
            f"Live Probe {target['health_url']} -> {post_probe['status']} (HTTP {post_probe['http_code']}, {post_probe['latency_ms']}ms)"
            if post_probe and target
            else "Manual health verification required"
        ),
        "requires_verification": True,
    }

    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE remediations
            SET status = 'Executed', simulation_result_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (json.dumps(exec_result), now, req.remediation_id),
        )
        conn.execute("UPDATE incidents SET status = 'EXECUTED', updated_at = ? WHERE id = ?", (now, incident_id))
        record_audit(
            conn,
            incident_id,
            req.actor.strip(),
            "REAL_REMEDIATION_EXECUTED",
            {"remediation_id": req.remediation_id, "mode": action_type, "status": action_status},
        )
        updated = conn.execute("SELECT * FROM remediations WHERE id = ?", (req.remediation_id,)).fetchone()
        return row_to_remediation(updated)


async def verify_real_remediation(
    incident_id: str,
    req: VerifyOutcomeRequest,
    *,
    db_path: str | None = None,
) -> RemediationRecord:
    """Verify remediation outcome using a real live target HTTP probe (or manual check)."""
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        rem_row = conn.execute(
            "SELECT * FROM remediations WHERE id = ? AND incident_id = ?",
            (req.remediation_id, incident_id),
        ).fetchone()
        if rem_row is None:
            raise KeyError(f"Remediation {req.remediation_id} for {incident_id} not found")
        if rem_row["status"] not in ("Executed", "Simulated", "Approved"):
            raise ValueError(
                f"Cannot verify remediation {req.remediation_id} in status '{rem_row['status']}'; must be Executed or Approved."
            )
        inc_row = conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
        target_row = None
        if inc_row and inc_row["target_id"]:
            target_row = conn.execute(
                "SELECT * FROM monitored_targets WHERE id = ?", (inc_row["target_id"],)
            ).fetchone()

    live_probe = None
    if target_row:
        live_probe = await probe_target_http(target_row["health_url"])

    if req.passed is not None:
        passed = req.passed
    elif live_probe is not None:
        passed = live_probe["status"] == "UP"
    else:
        raise ValueError("passed=true/false is required when no live target health_url is attached.")

    new_status = "Verified" if passed else "Failed"
    default_note = (
        f"Live probe passed: {live_probe['status']} (HTTP {live_probe['http_code']}, {live_probe['latency_ms']}ms)."
        if live_probe and passed
        else (
            f"Live probe STILL UNHEALTHY: {live_probe['status']} (HTTP {live_probe['http_code']}): {live_probe['error_message']}"
            if live_probe and not passed
            else ("Verified manually by engineer." if passed else "Verification failed manually.")
        )
    )

    verification_result = {
        "passed": passed,
        "verified_by": req.actor.strip(),
        "verified_at": now,
        "live_probe": live_probe,
        "notes": req.verification_notes.strip() or default_note,
    }

    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE remediations
            SET status = ?, verification_result_json = ?, updated_at = ?
            WHERE id = ?
            """,
            (new_status, json.dumps(verification_result), now, req.remediation_id),
        )
        if live_probe and target_row:
            conn.execute(
                """
                UPDATE monitored_targets
                SET last_status = ?, last_http_code = ?, last_latency_ms = ?,
                    last_error = ?, last_checked_at = ?,
                    active_incident_id = CASE WHEN ? THEN NULL ELSE active_incident_id END
                WHERE id = ?
                """,
                (
                    live_probe["status"],
                    live_probe["http_code"],
                    live_probe["latency_ms"],
                    live_probe["error_message"],
                    now,
                    1 if passed else 0,
                    target_row["id"],
                ),
            )
        if passed:
            conn.execute(
                "UPDATE incidents SET status = 'RESOLVED', resolved_at = ?, updated_at = ? WHERE id = ?",
                (now, now, incident_id),
            )
        else:
            conn.execute(
                "UPDATE incidents SET status = 'PENDING_APPROVAL', updated_at = ? WHERE id = ?",
                (now, incident_id),
            )

        record_audit(
            conn,
            incident_id,
            req.actor.strip(),
            "LIVE_VERIFICATION_PASSED" if passed else "LIVE_VERIFICATION_FAILED",
            {"remediation_id": req.remediation_id, "passed": passed, "notes": verification_result["notes"]},
        )
        updated = conn.execute("SELECT * FROM remediations WHERE id = ?", (req.remediation_id,)).fetchone()
        return row_to_remediation(updated)
