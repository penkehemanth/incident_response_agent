"""FastAPI entrypoint for IncidentIQ Real-World Monitoring & Remediation."""

import asyncio
from contextlib import asynccontextmanager, suppress
from dataclasses import asdict
from typing import Any

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.config import get_settings
from backend.database import init_db
from backend.routes import analytics, incidents, memory, targets
from memory.hindsight_client import check_hindsight_health, ensure_sre_bank
from monitor.watcher import check_all_targets, ensure_default_target


async def _background_monitor_loop() -> None:
    """Periodic HTTP/log monitor checking enabled targets cleanly."""
    cfg = get_settings()
    interval = max(5, int(cfg.monitor_poll_seconds))
    while True:
        await asyncio.sleep(interval)
        if not targets.is_auto_monitor_enabled():
            continue
        try:
            await check_all_targets(auto_investigate=True)
        except Exception:
            pass


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite schema, default live target, and optional monitor loop."""
    init_db()
    ensure_default_target()
    task = asyncio.create_task(_background_monitor_loop())
    try:
        yield
    finally:
        task.cancel()
        with suppress(asyncio.CancelledError):
            await task


def create_app(start_background_monitor: bool = True) -> FastAPI:
    """Create and configure the IncidentIQ Real FastAPI application."""
    settings = get_settings()

    @asynccontextmanager
    async def _lifespan(_app: FastAPI):
        init_db()
        ensure_default_target()
        await ensure_sre_bank()
        bg_task = asyncio.create_task(_background_monitor_loop()) if start_background_monitor else None
        try:
            yield
        finally:
            if bg_task is not None:
                bg_task.cancel()
                with suppress(asyncio.CancelledError):
                    await bg_task

    app = FastAPI(
        title="IncidentIQ Real — Live Website, Log & Service Healing Agent",
        description="Monitors live HTTP sites/APIs and logs, diagnoses with Hindsight + Groq, and executes human-approved allowlisted actions.",
        version=settings.app_version,
        lifespan=_lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=settings.cors_origin_list + ["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(targets.router)
    app.include_router(incidents.router)
    app.include_router(memory.router)
    app.include_router(analytics.router)

    @app.get("/api/health")
    async def health_check() -> dict[str, Any]:
        hindsight_status = await check_hindsight_health()
        return {
            "status": "ok",
            "mode": "REAL_WORLD_MONITOR",
            "app": settings.app_name,
            "version": settings.app_version,
            "sqlite": "connected",
            "auto_monitor": targets.is_auto_monitor_enabled(),
            "groq": {
                "configured": bool(settings.groq_api_key.strip()),
                "primary_model": settings.groq_model,
                "fallback_model": settings.groq_fallback_model,
            },
            "hindsight": asdict(hindsight_status),
        }

    return app


app = create_app()

if __name__ == "__main__":
    import uvicorn

    cfg = get_settings()
    uvicorn.run("backend.main:app", host=cfg.api_host, port=cfg.api_port, reload=False)
