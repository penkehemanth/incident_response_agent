"""Live monitored target management, HTTP/log checks, and sample target fault controls."""

from typing import Any
import httpx
from fastapi import APIRouter, HTTPException

from backend.config import get_settings
from backend.database import get_connection
from backend.schemas import TargetCreateRequest
from monitor.watcher import (
    check_all_targets,
    check_target_and_ingest,
    read_log_tail,
    register_target,
    serialize_target,
)

router = APIRouter(prefix="/api/targets", tags=["live-monitoring"])

_AUTO_MONITOR_ENABLED = {"active": True}


def is_auto_monitor_enabled() -> bool:
    return _AUTO_MONITOR_ENABLED["active"]


@router.get("")
def list_targets() -> dict[str, Any]:
    """List all monitored live websites, APIs, and local services."""
    with get_connection() as conn:
        rows = conn.execute("SELECT * FROM monitored_targets ORDER BY id ASC").fetchall()
        targets = [serialize_target(r) for r in rows]
        checks = [
            dict(c)
            for c in conn.execute(
                "SELECT * FROM target_checks ORDER BY id DESC LIMIT 25"
            ).fetchall()
        ]
    return {
        "targets": targets,
        "recent_checks": checks,
        "auto_monitor": _AUTO_MONITOR_ENABLED["active"],
    }


@router.post("")
def create_or_update_target(req: TargetCreateRequest) -> dict[str, Any]:
    """Register a live website URL, API health endpoint, or watched log file."""
    try:
        target = register_target(req)
        return {"target": target}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.delete("/{target_id}")
def delete_target(target_id: str) -> dict[str, Any]:
    with get_connection() as conn:
        cur = conn.execute("DELETE FROM monitored_targets WHERE id = ?", (target_id,))
        if cur.rowcount == 0:
            raise HTTPException(status_code=404, detail=f"Target {target_id} not found")
    return {"deleted": target_id}


@router.post("/check-all")
async def check_all_now(auto_investigate: bool = True) -> dict[str, Any]:
    """Immediately probe all monitored targets and auto-open incidents for any failures."""
    results = await check_all_targets(auto_investigate=auto_investigate)
    return {"results": results, "checked": len(results)}


@router.post("/{target_id}/check")
async def check_single_target(target_id: str, auto_investigate: bool = True) -> dict[str, Any]:
    """Immediately probe a specific monitored target."""
    try:
        return await check_target_and_ingest(target_id, auto_investigate=auto_investigate)
    except KeyError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{target_id}/logs")
def get_target_log_tail(target_id: str) -> dict[str, Any]:
    """Read tail lines from an allowlisted log file attached to a target."""
    with get_connection() as conn:
        row = conn.execute("SELECT * FROM monitored_targets WHERE id = ?", (target_id,)).fetchone()
        if row is None:
            raise HTTPException(status_code=404, detail=f"Target {target_id} not found")
    tail = read_log_tail(row["log_file_path"], max_lines=50)
    return {"target_id": target_id, "log_file_path": row["log_file_path"], "lines": tail.splitlines()}


@router.post("/auto-monitor")
def toggle_auto_monitor(enabled: bool) -> dict[str, Any]:
    """Enable or pause background HTTP/log polling."""
    _AUTO_MONITOR_ENABLED["active"] = enabled
    return {"auto_monitor": enabled}


@router.post("/sample-fault/{fault_type}")
async def trigger_sample_target_fault(fault_type: str) -> dict[str, Any]:
    """Trigger a real fault (or recovery) on the built-in live Payment Gateway target (port 9001) and probe immediately."""
    allowed = {
        "db-pool-exhaust": "/chaos/db-pool-exhaust",
        "auth-expired": "/chaos/auth-expired",
        "upstream-fail": "/chaos/upstream-fail",
        "memory-leak": "/chaos/memory-leak",
        "recover-all": "/admin/recover-all",
    }
    if fault_type not in allowed:
        raise HTTPException(status_code=400, detail=f"Unsupported fault_type '{fault_type}'")

    base = get_settings().target_service_url.rstrip("/")
    url = f"{base}{allowed[fault_type]}"
    try:
        async with httpx.AsyncClient(timeout=5.0) as client:
            resp = await client.post(url)
        probe_out = await check_target_and_ingest("TGT-001", auto_investigate=True)
        return {
            "sample_target_response": resp.json() if resp.headers.get("content-type", "").startswith("application/json") else resp.text,
            "monitor_result": probe_out,
        }
    except Exception as exc:
        raise HTTPException(
            status_code=503,
            detail=f"Live sample target service ({base}) unreachable: {type(exc).__name__}: {exc}",
        ) from exc
