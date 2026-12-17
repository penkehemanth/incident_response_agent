"""Live Payment Gateway microservice target (port 9001) writing real logs and health responses."""

from contextlib import asynccontextmanager
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from fastapi import FastAPI, Response
from fastapi.middleware.cors import CORSMiddleware

BASE_DIR = Path(__file__).resolve().parent.parent
LOG_FILE = BASE_DIR / "logs" / "target_service.log"
LOG_FILE.parent.mkdir(parents=True, exist_ok=True)


def _append_log(level: str, message: str) -> None:
    ts = datetime.now(timezone.utc).isoformat()
    with LOG_FILE.open("a", encoding="utf-8") as fh:
        fh.write(f"{ts} [{level}] {message}\n")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    _append_log("INFO", "Payment Gateway Live Target started cleanly on port 9001")
    yield


app = FastAPI(title="Payment Gateway Live Target", version="1.0.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

STATE: dict[str, Any] = {
    "fault": None,  # None | "db_pool" | "auth_expired" | "upstream_fail" | "memory_leak"
    "cpu": 34.0,
    "memory": 48.0,
    "active_connections": 12,
    "max_connections": 100,
    "error_rate_pct": 0.0,
}


@app.get("/health")
def health(response: Response) -> dict[str, Any]:
    """Real health endpoint probed by IncidentIQ monitor and post-fix verifier."""
    fault = STATE["fault"]
    if fault == "db_pool":
        response.status_code = 503
        _append_log("ERROR", "PaymentService unavailable HTTP Status: 503 Database connection pool exhausted Active connections: 100/100")
        return {
            "status": "DOWN",
            "service": "Payment Gateway",
            "error": "Database connection pool exhausted (Active connections: 100/100)",
            "metrics": dict(STATE),
        }
    if fault == "auth_expired":
        response.status_code = 401
        _append_log("ERROR", "AuthMiddleware HTTP Status: 401 JWT expired or invalid signing key in JWKS cache")
        return {
            "status": "DOWN",
            "service": "Payment Gateway",
            "error": "Expired JWT signing key causing HTTP 401 failures",
            "metrics": dict(STATE),
        }
    if fault == "upstream_fail":
        response.status_code = 503
        _append_log("ERROR", "PaymentService HTTP Status: 503 Upstream gateway unavailable: ECONNREFUSED partner-gateway:443 (Local DB pool healthy 14/100)")
        return {
            "status": "DOWN",
            "service": "Payment Gateway",
            "error": "Upstream dependency unreachable: ECONNREFUSED partner-gateway:443",
            "metrics": dict(STATE),
        }
    if fault == "memory_leak":
        response.status_code = 503
        _append_log("ERROR", "PaymentService HTTP Status: 503 OutOfMemoryError: heap exhaustion memory usage exceeded 96%")
        return {
            "status": "DOWN",
            "service": "Payment Gateway",
            "error": "Heap exhaustion / memory leak (96% memory)",
            "metrics": dict(STATE),
        }

    return {
        "status": "UP",
        "service": "Payment Gateway",
        "metrics": dict(STATE),
    }


@app.get("/state")
def get_state() -> dict[str, Any]:
    return {"fault": STATE["fault"], "metrics": dict(STATE), "log_file": str(LOG_FILE)}


# --- Fault triggers (for testing real outage detection & healing) ---
@app.post("/chaos/db-pool-exhaust")
def trigger_db_pool() -> dict[str, Any]:
    STATE.update({"fault": "db_pool", "cpu": 76.0, "memory": 71.0, "active_connections": 100, "max_connections": 100, "error_rate_pct": 44.0})
    _append_log("ERROR", "PaymentService unavailable HTTP Status: 503")
    _append_log("ERROR", "HikariPool-1: Connection pool exhausted - Active connections: 100/100")
    _append_log("ERROR", "Database connection timeout exceeded waiting for free connection")
    return {"triggered": "db_pool", "status": "DOWN"}


@app.post("/chaos/auth-expired")
def trigger_auth_expired() -> dict[str, Any]:
    STATE.update({"fault": "auth_expired", "cpu": 45.0, "memory": 54.0, "active_connections": 18, "max_connections": 100, "error_rate_pct": 85.0})
    _append_log("ERROR", "AuthMiddleware: HTTP Status 401 Unauthorized - JWT expired or invalid signing key")
    _append_log("ERROR", "Token validation failed: kid=auth-2026-q4 missing in cached JWKS")
    return {"triggered": "auth_expired", "status": "DOWN"}


@app.post("/chaos/upstream-fail")
def trigger_upstream_fail() -> dict[str, Any]:
    STATE.update({"fault": "upstream_fail", "cpu": 39.0, "memory": 52.0, "active_connections": 14, "max_connections": 100, "error_rate_pct": 52.0})
    _append_log("ERROR", "PaymentService HTTP Status: 503")
    _append_log("ERROR", "Upstream gateway unavailable: ECONNREFUSED partner-gateway.example:443")
    _append_log("INFO", "Local DB connection pool healthy: active connections 14/100")
    return {"triggered": "upstream_fail", "status": "DOWN"}


@app.post("/chaos/memory-leak")
def trigger_memory_leak() -> dict[str, Any]:
    STATE.update({"fault": "memory_leak", "cpu": 88.0, "memory": 96.0, "active_connections": 24, "max_connections": 100, "error_rate_pct": 37.0})
    _append_log("ERROR", "java.lang.OutOfMemoryError: heap space / GC overhead limit exceeded")
    _append_log("WARN", "Memory usage exceeded 96% on payment-gateway-live")
    return {"triggered": "memory_leak", "status": "DOWN"}


# --- Allowlisted Real Admin Remediation Endpoints ---
@app.post("/admin/reset-db-pool")
def admin_reset_db_pool() -> dict[str, Any]:
    if STATE["fault"] == "db_pool":
        STATE.update({"fault": None, "cpu": 34.0, "memory": 48.0, "active_connections": 22, "max_connections": 150, "error_rate_pct": 0.0})
        _append_log("INFO", "ADMIN REMEDIATION: Terminated idle DB transactions and expanded pool max_size=150 -> service healthy")
        return {"action": "reset_db_pool", "healed": True, "remaining_fault": None}
    _append_log("WARN", f"ADMIN REMEDIATION: DB pool reset ran, but active fault is '{STATE['fault']}' (still degraded)")
    return {"action": "reset_db_pool", "healed": False, "remaining_fault": STATE["fault"]}


@app.post("/admin/rotate-auth-key")
def admin_rotate_auth_key() -> dict[str, Any]:
    if STATE["fault"] == "auth_expired":
        STATE.update({"fault": None, "cpu": 32.0, "memory": 47.0, "error_rate_pct": 0.0})
        _append_log("INFO", "ADMIN REMEDIATION: Rotated signing key and flushed JWKS cache -> auth healthy")
        return {"action": "rotate_auth_key", "healed": True, "remaining_fault": None}
    return {"action": "rotate_auth_key", "healed": False, "remaining_fault": STATE["fault"]}


@app.post("/admin/enable-failover")
def admin_enable_failover() -> dict[str, Any]:
    if STATE["fault"] == "upstream_fail":
        STATE.update({"fault": None, "cpu": 36.0, "memory": 49.0, "error_rate_pct": 0.0})
        _append_log("INFO", "ADMIN REMEDIATION: Activated upstream circuit breaker and switched to standby gateway -> service healthy")
        return {"action": "enable_failover", "healed": True, "remaining_fault": None}
    return {"action": "enable_failover", "healed": False, "remaining_fault": STATE["fault"]}


@app.post("/admin/clear-cache-gc")
def admin_clear_cache_gc() -> dict[str, Any]:
    if STATE["fault"] == "memory_leak":
        STATE.update({"fault": None, "cpu": 35.0, "memory": 46.0, "error_rate_pct": 0.0})
        _append_log("INFO", "ADMIN REMEDIATION: Evicted unbounded cache and triggered rolling restart -> memory stabilized at 46%")
        return {"action": "clear_cache_gc", "healed": True, "remaining_fault": None}
    return {"action": "clear_cache_gc", "healed": False, "remaining_fault": STATE["fault"]}


@app.post("/admin/recover-all")
def admin_recover_all() -> dict[str, Any]:
    STATE.update({"fault": None, "cpu": 34.0, "memory": 48.0, "active_connections": 12, "max_connections": 100, "error_rate_pct": 0.0})
    _append_log("INFO", "ADMIN REMEDIATION: Full manual recovery applied -> all systems healthy")
    return {"action": "recover_all", "healed": True, "remaining_fault": None}


if __name__ == "__main__":
    import uvicorn

    uvicorn.run("sample_target_app.app:app", host="127.0.0.1", port=9001, reload=False)
