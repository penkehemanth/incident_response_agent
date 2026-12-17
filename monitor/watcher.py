"""Real HTTP website/API probe and local log-file watcher with deduplicated incident intake."""

import asyncio
import json
from pathlib import Path
import re
import time
from typing import Any
from urllib.parse import urlparse

import httpx

from agent.orchestrator import run_full_investigation
from analysis.severity import analyze_incident_logs
from backend.config import BASE_DIR, Settings, get_settings
from backend.database import get_connection, record_audit, utc_now_iso
from backend.schemas import IncidentMetrics, TargetCreateRequest


def _validate_http_url(url: str) -> str:
    parsed = urlparse(url.strip())
    if parsed.scheme not in ("http", "https") or not parsed.netloc:
        raise ValueError("health_url must be a valid http:// or https:// URL")
    return url.strip()


def _resolve_safe_log_path(log_file_path: str | None, settings: Settings) -> Path | None:
    """Resolve optional log path only if inside ALLOWED_LOG_DIRS."""
    if not log_file_path or not log_file_path.strip():
        return None
    raw = Path(log_file_path.strip())
    resolved = (BASE_DIR / raw).resolve() if not raw.is_absolute() else raw.resolve()
    allowed_dirs = settings.allowed_log_dir_paths
    if not any(resolved == d or d in resolved.parents for d in allowed_dirs):
        raise ValueError(f"Log file '{log_file_path}' is outside ALLOWED_LOG_DIRS")
    return resolved


def read_log_tail(log_file_path: str | None, max_lines: int = 35, settings: Settings | None = None) -> str:
    """Safely read the most recent lines from an allowlisted local log file."""
    cfg = settings or get_settings()
    try:
        resolved = _resolve_safe_log_path(log_file_path, cfg)
    except ValueError:
        return ""
    if resolved is None or not resolved.exists() or not resolved.is_file():
        return ""
    try:
        lines = resolved.read_text(encoding="utf-8", errors="replace").splitlines()
        return "\n".join(lines[-max_lines:])
    except OSError:
        return ""


def register_target(req: TargetCreateRequest, *, db_path: str | None = None, settings: Settings | None = None) -> dict[str, Any]:
    """Create or update a monitored website, API endpoint, and optional local log path."""
    cfg = settings or get_settings()
    clean_url = _validate_http_url(req.health_url)
    if req.log_file_path:
        _resolve_safe_log_path(req.log_file_path, cfg)

    now = utc_now_iso()
    with get_connection(db_path) as conn:
        target_id = (req.target_id or "").strip()
        if not target_id:
            rows = conn.execute("SELECT id FROM monitored_targets").fetchall()
            max_n = 0
            for r in rows:
                m = re.search(r"(\d+)$", r["id"])
                if m:
                    max_n = max(max_n, int(m.group(1)))
            target_id = f"TGT-{max_n + 1:03d}"

        conn.execute(
            """
            INSERT INTO monitored_targets (
                id, name, service, environment, health_url, log_file_path,
                remediation_map_json, enabled, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?, 1, ?)
            ON CONFLICT(id) DO UPDATE SET
                name=excluded.name,
                service=excluded.service,
                environment=excluded.environment,
                health_url=excluded.health_url,
                log_file_path=excluded.log_file_path,
                remediation_map_json=excluded.remediation_map_json,
                enabled=1
            """,
            (
                target_id,
                req.name.strip(),
                req.service.strip(),
                req.environment.strip(),
                clean_url,
                req.log_file_path.strip() if req.log_file_path else None,
                json.dumps(req.remediation_map),
                now,
            ),
        )
        row = conn.execute("SELECT * FROM monitored_targets WHERE id = ?", (target_id,)).fetchone()
    return serialize_target(row)


def serialize_target(row: Any) -> dict[str, Any]:
    d = dict(row)
    d["enabled"] = bool(d["enabled"])
    d["remediation_map"] = json.loads(d.pop("remediation_map_json") or "{}")
    return d


def ensure_default_target(*, db_path: str | None = None, settings: Settings | None = None) -> dict[str, Any]:
    """Ensure the built-in live Payment Gateway target (port 9001) is registered once."""
    cfg = settings or get_settings()
    with get_connection(db_path) as conn:
        existing = conn.execute("SELECT * FROM monitored_targets WHERE id = 'TGT-001'").fetchone()
        if existing:
            return serialize_target(existing)

    base = cfg.target_service_url.rstrip("/")
    return register_target(
        TargetCreateRequest(
            target_id="TGT-001",
            name="Live Payment Gateway (Port 9001)",
            service="Payment API",
            environment="production",
            health_url=f"{base}/health",
            log_file_path="logs/target_service.log",
            remediation_map={
                "simulate_db_pool_tuning": f"{base}/admin/reset-db-pool",
                "simulate_token_key_rotation": f"{base}/admin/rotate-auth-key",
                "simulate_upstream_circuit_breaker": f"{base}/admin/enable-failover",
                "simulate_pod_rolling_restart_heap": f"{base}/admin/clear-cache-gc",
                "simulate_diagnostic_health_check": f"{base}/health",
            },
        ),
        db_path=db_path,
        settings=cfg,
    )


async def probe_target_http(health_url: str, timeout_s: float = 6.0) -> dict[str, Any]:
    """Perform a real HTTP GET probe against a target site or API health endpoint."""
    started = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=timeout_s, follow_redirects=True) as client:
            resp = await client.get(health_url)
        latency_ms = round((time.perf_counter() - started) * 1000.0, 1)

        parsed_metrics: dict[str, Any] = {}
        error_msg = None
        body_excerpt = resp.text[:400]
        try:
            payload = resp.json()
            if isinstance(payload, dict):
                if isinstance(payload.get("metrics"), dict):
                    parsed_metrics = payload["metrics"]
                if payload.get("error"):
                    error_msg = str(payload["error"])
        except Exception:
            pass

        if resp.status_code >= 400:
            status = "DOWN"
            if not error_msg:
                error_msg = f"HTTP Status {resp.status_code}: {body_excerpt[:180]}"
        elif latency_ms >= 3500:
            status = "DEGRADED"
            error_msg = f"High response latency ({latency_ms}ms >= 3500ms)"
        else:
            status = "UP"

        return {
            "status": status,
            "http_code": resp.status_code,
            "latency_ms": latency_ms,
            "error_message": error_msg,
            "metrics": parsed_metrics,
            "body_excerpt": body_excerpt,
        }
    except Exception as exc:
        latency_ms = round((time.perf_counter() - started) * 1000.0, 1)
        return {
            "status": "DOWN",
            "http_code": None,
            "latency_ms": latency_ms,
            "error_message": f"{type(exc).__name__}: {exc}",
            "metrics": {},
            "body_excerpt": "",
        }


def _next_incident_id(conn: Any) -> str:
    rows = conn.execute("SELECT id FROM incidents").fetchall()
    max_num = 100
    for row in rows:
        m = re.search(r"(\d+)$", row["id"])
        if m:
            max_num = max(max_num, int(m.group(1)))
    return f"INC-{max_num + 1}"


_TARGET_LOCKS: dict[str, asyncio.Lock] = {}


def _get_target_lock(target_id: str) -> asyncio.Lock:
    lock = _TARGET_LOCKS.get(target_id)
    if lock is None:
        lock = asyncio.Lock()
        _TARGET_LOCKS[target_id] = lock
    return lock


async def check_target_and_ingest(
    target_id: str,
    *,
    auto_investigate: bool = True,
    db_path: str | None = None,
    settings: Settings | None = None,
    hindsight_client_override: Any | None = None,
    groq_client_override: Any | None = None,
) -> dict[str, Any]:
    """Probe a single monitored target under per-target lock; auto-open & investigate if unhealthy."""
    async with _get_target_lock(target_id):
        return await _check_target_locked(
            target_id,
            auto_investigate=auto_investigate,
            db_path=db_path,
            settings=settings,
            hindsight_client_override=hindsight_client_override,
            groq_client_override=groq_client_override,
        )


async def _check_target_locked(
    target_id: str,
    *,
    auto_investigate: bool = True,
    db_path: str | None = None,
    settings: Settings | None = None,
    hindsight_client_override: Any | None = None,
    groq_client_override: Any | None = None,
) -> dict[str, Any]:
    cfg = settings or get_settings()
    with get_connection(db_path) as conn:
        t_row = conn.execute("SELECT * FROM monitored_targets WHERE id = ?", (target_id,)).fetchone()
        if t_row is None:
            raise KeyError(f"Target {target_id} not found")
        target = serialize_target(t_row)

    probe = await probe_target_http(target["health_url"])
    now = utc_now_iso()

    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO target_checks (target_id, status, http_code, latency_ms, error_message, checked_at)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                target_id,
                probe["status"],
                probe["http_code"],
                probe["latency_ms"],
                probe["error_message"],
                now,
            ),
        )
        conn.execute(
            """
            UPDATE monitored_targets
            SET last_status = ?, last_http_code = ?, last_latency_ms = ?,
                last_error = ?, last_checked_at = ?
            WHERE id = ?
            """,
            (
                probe["status"],
                probe["http_code"],
                probe["latency_ms"],
                probe["error_message"],
                now,
                target_id,
            ),
        )

    created_incident_id: str | None = None
    dedup_incident_id: str | None = None

    if probe["status"] in ("DOWN", "DEGRADED"):
        active_inc_id = target.get("active_incident_id")
        open_existing = None
        if active_inc_id:
            with get_connection(db_path) as conn:
                open_existing = conn.execute(
                    "SELECT id, status FROM incidents WHERE id = ? AND status NOT IN ('RESOLVED', 'LEARNED')",
                    (active_inc_id,),
                ).fetchone()

        if open_existing:
            dedup_incident_id = open_existing["id"]
        else:
            log_tail = read_log_tail(target.get("log_file_path"), settings=cfg)
            probe_line = (
                f"{now} [ERROR] HealthProbe {target['health_url']} -> "
                f"HTTP {probe['http_code'] or 'CONN_ERR'} ({probe['latency_ms']}ms): {probe['error_message']}"
            )
            combined_logs = "\n".join(part for part in [log_tail, probe_line] if part)

            raw_metrics = probe.get("metrics") or {}
            metrics = IncidentMetrics(
                cpu=raw_metrics.get("cpu"),
                memory=raw_metrics.get("memory"),
                latency_ms=probe["latency_ms"],
                error_rate_pct=raw_metrics.get("error_rate_pct", 100.0 if probe["status"] == "DOWN" else 0.0),
                active_connections=raw_metrics.get("active_connections"),
                max_connections=raw_metrics.get("max_connections"),
            )
            description = probe["error_message"] or f"Target {target['name']} reported {probe['status']}"
            analysis = analyze_incident_logs(
                service=target["service"],
                description=description,
                raw_logs=combined_logs,
                metrics=metrics,
            )

            with get_connection(db_path) as conn:
                created_incident_id = _next_incident_id(conn)
                title = f"{target['name']} — HTTP {probe['http_code'] or 'Unreachable'} ({probe['status']})"
                conn.execute(
                    """
                    INSERT INTO incidents (
                        id, target_id, title, service, environment, description, raw_logs, sanitized_logs,
                        redacted_secret_count, injection_detected, metrics_json, category, severity,
                        severity_rationale, symptoms_json, error_signatures_json, status,
                        is_synthetic, created_at, updated_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'ANALYZED', 0, ?, ?)
                    """,
                    (
                        created_incident_id,
                        target_id,
                        title,
                        target["service"],
                        target["environment"],
                        description,
                        combined_logs,
                        analysis.sanitized_logs,
                        analysis.redacted_secret_count,
                        1 if analysis.injection_detected else 0,
                        metrics.model_dump_json(),
                        analysis.category,
                        analysis.severity,
                        analysis.severity_rationale,
                        json.dumps(analysis.symptoms),
                        json.dumps(analysis.error_signatures),
                        now,
                        now,
                    ),
                )
                conn.execute(
                    "UPDATE monitored_targets SET active_incident_id = ? WHERE id = ?",
                    (created_incident_id, target_id),
                )
                record_audit(
                    conn,
                    created_incident_id,
                    "live_monitor",
                    "LIVE_OUTAGE_DETECTED",
                    {
                        "target_id": target_id,
                        "health_url": target["health_url"],
                        "http_code": probe["http_code"],
                        "latency_ms": probe["latency_ms"],
                    },
                )

            if auto_investigate and created_incident_id:
                await run_full_investigation(
                    created_incident_id,
                    db_path=db_path,
                    settings=cfg,
                    hindsight_client_override=hindsight_client_override,
                    groq_client_override=groq_client_override,
                )

    with get_connection(db_path) as conn:
        updated_target = serialize_target(
            conn.execute("SELECT * FROM monitored_targets WHERE id = ?", (target_id,)).fetchone()
        )

    return {
        "target": updated_target,
        "probe": probe,
        "incident_created": created_incident_id,
        "existing_open_incident": dedup_incident_id,
    }


async def check_all_targets(
    *,
    auto_investigate: bool = True,
    db_path: str | None = None,
    settings: Settings | None = None,
) -> list[dict[str, Any]]:
    """Run live checks across all enabled monitored targets."""
    with get_connection(db_path) as conn:
        rows = conn.execute("SELECT id FROM monitored_targets WHERE enabled = 1 ORDER BY id").fetchall()
    results = []
    for r in rows:
        results.append(
            await check_target_and_ingest(
                r["id"],
                auto_investigate=auto_investigate,
                db_path=db_path,
                settings=settings,
            )
        )
    return results
