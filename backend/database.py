"""SQLite persistence layer for IncidentIQ Real monitoring, workflows, and audits."""

from contextlib import contextmanager
from datetime import datetime, timezone
import json
from pathlib import Path
import sqlite3
from typing import Any, Iterator

from backend.config import get_settings


def utc_now_iso() -> str:
    """Return current UTC timestamp in ISO-8601 format."""
    return datetime.now(timezone.utc).isoformat()


def get_db_path(db_path: str | None = None) -> Path:
    """Resolve and ensure parent directory exists for SQLite database."""
    target = Path(db_path or get_settings().sqlite_db_path)
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


@contextmanager
def get_connection(db_path: str | None = None) -> Iterator[sqlite3.Connection]:
    """Yield a configured SQLite connection and commit/rollback cleanly."""
    resolved = get_db_path(db_path)
    conn = sqlite3.connect(str(resolved), check_same_thread=False)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db(db_path: str | None = None) -> None:
    """Initialize IncidentIQ Real SQLite schema if missing."""
    schema_sql = """
    CREATE TABLE IF NOT EXISTS monitored_targets (
        id TEXT PRIMARY KEY,
        name TEXT NOT NULL,
        service TEXT NOT NULL,
        environment TEXT NOT NULL DEFAULT 'production',
        health_url TEXT NOT NULL,
        log_file_path TEXT NULL,
        remediation_map_json TEXT NOT NULL DEFAULT '{}',
        enabled INTEGER NOT NULL DEFAULT 1,
        last_status TEXT NOT NULL DEFAULT 'UNKNOWN',
        last_http_code INTEGER NULL,
        last_latency_ms REAL NULL,
        last_error TEXT NULL,
        last_checked_at TEXT NULL,
        active_incident_id TEXT NULL,
        created_at TEXT NOT NULL
    );

    CREATE TABLE IF NOT EXISTS target_checks (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        target_id TEXT NOT NULL,
        status TEXT NOT NULL,
        http_code INTEGER NULL,
        latency_ms REAL NULL,
        error_message TEXT NULL,
        checked_at TEXT NOT NULL,
        FOREIGN KEY (target_id) REFERENCES monitored_targets(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS incidents (
        id TEXT PRIMARY KEY,
        target_id TEXT NULL,
        title TEXT NOT NULL,
        service TEXT NOT NULL,
        environment TEXT NOT NULL DEFAULT 'production',
        description TEXT NOT NULL,
        raw_logs TEXT NOT NULL,
        sanitized_logs TEXT NOT NULL,
        redacted_secret_count INTEGER NOT NULL DEFAULT 0,
        injection_detected INTEGER NOT NULL DEFAULT 0,
        metrics_json TEXT NOT NULL DEFAULT '{}',
        category TEXT NOT NULL DEFAULT 'Unknown',
        severity TEXT NOT NULL DEFAULT 'MEDIUM',
        severity_rationale TEXT NOT NULL DEFAULT '',
        symptoms_json TEXT NOT NULL DEFAULT '[]',
        error_signatures_json TEXT NOT NULL DEFAULT '[]',
        status TEXT NOT NULL DEFAULT 'OPEN',
        is_synthetic INTEGER NOT NULL DEFAULT 0,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        resolved_at TEXT NULL
    );

    CREATE TABLE IF NOT EXISTS investigations (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        incident_id TEXT NOT NULL,
        observed_facts_json TEXT NOT NULL,
        hindsight_matches_json TEXT NOT NULL,
        hindsight_reflect_summary TEXT NOT NULL DEFAULT '',
        hindsight_status TEXT NOT NULL DEFAULT 'not_queried',
        ai_diagnosis_json TEXT NOT NULL,
        created_at TEXT NOT NULL,
        FOREIGN KEY (incident_id) REFERENCES incidents(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS remediations (
        id TEXT PRIMARY KEY,
        incident_id TEXT NOT NULL,
        rank INTEGER NOT NULL,
        runbook_id TEXT NOT NULL,
        runbook_version TEXT NOT NULL DEFAULT 'v1.0',
        action_title TEXT NOT NULL,
        action_description TEXT NOT NULL,
        rationale TEXT NOT NULL,
        supporting_incident_id TEXT NULL,
        historical_outcome TEXT NOT NULL DEFAULT 'none',
        risk_level TEXT NOT NULL DEFAULT 'MEDIUM',
        expected_impact TEXT NOT NULL,
        verification_steps_json TEXT NOT NULL DEFAULT '[]',
        rollback_procedure TEXT NOT NULL,
        simulation_key TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'Proposed',
        approved_by TEXT NULL,
        approved_at TEXT NULL,
        rejection_reason TEXT NULL,
        simulation_result_json TEXT NULL,
        verification_result_json TEXT NULL,
        created_at TEXT NOT NULL,
        updated_at TEXT NOT NULL,
        FOREIGN KEY (incident_id) REFERENCES incidents(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS audit_logs (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        incident_id TEXT NOT NULL,
        actor TEXT NOT NULL,
        event_type TEXT NOT NULL,
        details_json TEXT NOT NULL DEFAULT '{}',
        created_at TEXT NOT NULL,
        FOREIGN KEY (incident_id) REFERENCES incidents(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS postmortems (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        incident_id TEXT NOT NULL UNIQUE,
        actual_root_cause TEXT NOT NULL,
        ai_hypothesis_matched INTEGER NOT NULL DEFAULT 1,
        investigation_performed TEXT NOT NULL,
        resolution_steps_json TEXT NOT NULL DEFAULT '[]',
        successful_remediation TEXT NOT NULL,
        failed_attempts_json TEXT NOT NULL DEFAULT '[]',
        runbook_used TEXT NOT NULL,
        runbook_version TEXT NOT NULL DEFAULT 'v1.0',
        recovery_time_minutes INTEGER NOT NULL,
        outcome TEXT NOT NULL,
        recurred INTEGER NOT NULL DEFAULT 0,
        engineer_feedback TEXT NOT NULL,
        lessons_learned TEXT NOT NULL,
        verified_by TEXT NOT NULL,
        verified_at TEXT NOT NULL,
        hindsight_retained INTEGER NOT NULL DEFAULT 0,
        hindsight_document_id TEXT NULL,
        hindsight_retained_at TEXT NULL,
        hindsight_error TEXT NULL,
        FOREIGN KEY (incident_id) REFERENCES incidents(id) ON DELETE CASCADE
    );

    CREATE TABLE IF NOT EXISTS memory_records (
        incident_id TEXT PRIMARY KEY,
        document_id TEXT NOT NULL,
        content_hash TEXT NOT NULL,
        bank_id TEXT NOT NULL,
        service TEXT NOT NULL,
        environment TEXT NOT NULL,
        root_cause TEXT NOT NULL,
        runbook_id TEXT NOT NULL,
        outcome TEXT NOT NULL,
        recall_count INTEGER NOT NULL DEFAULT 0,
        last_recalled_at TEXT NULL,
        retained_at TEXT NOT NULL,
        hindsight_operation_id TEXT NULL,
        retention_mode TEXT NOT NULL
    );
    """
    with get_connection(db_path) as conn:
        conn.executescript(schema_sql)


def record_audit(
    conn: sqlite3.Connection,
    incident_id: str,
    actor: str,
    event_type: str,
    details: dict[str, Any] | None = None,
) -> None:
    """Insert an immutable audit event for an incident."""
    conn.execute(
        """
        INSERT INTO audit_logs (incident_id, actor, event_type, details_json, created_at)
        VALUES (?, ?, ?, ?, ?)
        """,
        (
            incident_id,
            actor,
            event_type,
            json.dumps(details or {}),
            utc_now_iso(),
        ),
    )


def reset_all_tables(db_path: str | None = None) -> None:
    """Clear incident workflow tables while preserving registered monitored targets."""
    with get_connection(db_path) as conn:
        conn.execute("DELETE FROM audit_logs")
        conn.execute("DELETE FROM postmortems")
        conn.execute("DELETE FROM remediations")
        conn.execute("DELETE FROM investigations")
        conn.execute("DELETE FROM incidents")
        conn.execute("DELETE FROM memory_records")
        conn.execute("DELETE FROM target_checks")
        conn.execute("UPDATE monitored_targets SET active_incident_id = NULL")
