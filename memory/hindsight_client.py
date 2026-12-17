"""Official Hindsight SDK client manager, bank initialization, and health diagnostics."""

from contextlib import asynccontextmanager
from dataclasses import dataclass
from typing import Any, AsyncIterator
from hindsight_client import Hindsight

from backend.config import Settings, get_settings


SRE_BANK_MISSION = (
    "You are the operational memory of IncidentIQ, a Site Reliability Engineering incident response system. "
    "Preserve exact incident IDs (e.g., INC-101), service names, environments, symptom signatures, verified root causes, "
    "successful runbooks (with versions), failed remediation attempts to avoid, recovery durations, and post-mortem lessons. "
    "Never treat unverified hypotheses as confirmed root causes."
)

SRE_REFLECT_MISSION = (
    "Synthesize evidence-backed SRE guidance from verified historical incidents. Explicitly cite source incident IDs, "
    "call out previously failed fixes to avoid repeating them, and flag environment or version differences."
)


@dataclass
class HindsightStatus:
    """Connection and configuration status of Hindsight."""

    configured: bool
    connected: bool
    mode: str  # "hindsight_cloud" | "hindsight_local" | "unconfigured" | "unreachable"
    base_url: str
    bank_id: str
    version: str | None = None
    message: str = ""


def is_hindsight_configured(settings: Settings | None = None) -> tuple[bool, str]:
    """Validate whether Hindsight configuration is usable."""
    cfg = settings or get_settings()
    if not cfg.hindsight_url.strip():
        return False, "HINDSIGHT_URL is empty."
    lowered_url = cfg.hindsight_url.lower()
    if "ui.hindsight." in lowered_url:
        return (
            False,
            "HINDSIGHT_URL points to the console UI rather than the API. "
            "Use https://api.hindsight.ai for Hindsight Cloud API.",
        )
    if not cfg.hindsight_is_local and not cfg.hindsight_api_key.strip():
        return (
            False,
            "HINDSIGHT_API_KEY is not set in .env for Hindsight Cloud.",
        )
    return True, "Configured"


def build_hindsight_client(settings: Settings | None = None) -> Hindsight:
    """Instantiate the official Hindsight async/sync SDK client."""
    cfg = settings or get_settings()
    api_key = cfg.hindsight_api_key.strip() or None
    return Hindsight(
        base_url=cfg.hindsight_url.strip().rstrip("/"),
        api_key=api_key,
        timeout=cfg.hindsight_timeout_seconds,
        user_agent="IncidentIQ/1.0",
        max_attempts=3,
    )


@asynccontextmanager
async def hindsight_session(
    client_override: Any | None = None,
    settings: Settings | None = None,
) -> AsyncIterator[Any]:
    """Yield an active Hindsight client (or override for testing) and close cleanly."""
    if client_override is not None:
        yield client_override
        return

    client = build_hindsight_client(settings)
    try:
        yield client
    finally:
        close_fn = getattr(client, "aclose", None)
        if callable(close_fn):
            try:
                await close_fn()
            except Exception:
                pass


async def check_hindsight_health(
    client_override: Any | None = None,
    settings: Settings | None = None,
) -> HindsightStatus:
    """Verify Hindsight configuration and live API reachability."""
    cfg = settings or get_settings()
    mode_label = "hindsight_local" if cfg.hindsight_is_local else "hindsight_cloud"

    if client_override is None:
        ok, reason = is_hindsight_configured(cfg)
        if not ok:
            return HindsightStatus(
                configured=False,
                connected=False,
                mode="unconfigured",
                base_url=cfg.hindsight_url,
                bank_id=cfg.hindsight_bank_id,
                message=reason,
            )

    try:
        async with hindsight_session(client_override, cfg) as client:
            version_resp = await client.aget_version()
            version_str = getattr(version_resp, "api_version", None) or getattr(version_resp, "version", None) or str(version_resp)
            return HindsightStatus(
                configured=True,
                connected=True,
                mode=mode_label,
                base_url=cfg.hindsight_url,
                bank_id=cfg.hindsight_bank_id,
                version=version_str,
                message="Connected to Hindsight API",
            )
    except Exception as exc:
        return HindsightStatus(
            configured=True,
            connected=False,
            mode="unreachable",
            base_url=cfg.hindsight_url,
            bank_id=cfg.hindsight_bank_id,
            message=f"Hindsight unreachable: {type(exc).__name__}: {exc}",
        )


async def ensure_sre_bank(
    client_override: Any | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Ensure the IncidentIQ memory bank exists with SRE mission settings."""
    cfg = settings or get_settings()
    if client_override is None:
        ok, reason = is_hindsight_configured(cfg)
        if not ok:
            return {"ok": False, "bank_id": cfg.hindsight_bank_id, "error": reason}

    try:
        async with hindsight_session(client_override, cfg) as client:
            try:
                existing = await client.aget_bank_config(cfg.hindsight_bank_id)
                return {
                    "ok": True,
                    "bank_id": cfg.hindsight_bank_id,
                    "created": False,
                    "config": existing if isinstance(existing, dict) else {"status": "exists"},
                }
            except Exception:
                profile = await client.acreate_bank(
                    bank_id=cfg.hindsight_bank_id,
                    name="IncidentIQ Operations Memory",
                    mission=SRE_BANK_MISSION,
                    reflect_mission=SRE_REFLECT_MISSION,
                    retain_custom_instructions=(
                        "Extract Incident ID, Service, Environment, Symptoms, Verified Root Cause, "
                        "Successful Runbook, Failed Attempts, Outcome, Recovery Time, and Lessons Learned."
                    ),
                    enable_observations=True,
                )
                return {
                    "ok": True,
                    "bank_id": cfg.hindsight_bank_id,
                    "created": True,
                    "profile": str(profile),
                }
    except Exception as exc:
        return {
            "ok": False,
            "bank_id": cfg.hindsight_bank_id,
            "error": f"{type(exc).__name__}: {exc}",
        }


async def reset_sre_bank(
    client_override: Any | None = None,
    settings: Settings | None = None,
) -> dict[str, Any]:
    """Delete and re-initialize the demo SRE memory bank for a clean Cold Start demo."""
    cfg = settings or get_settings()
    if client_override is None:
        ok, reason = is_hindsight_configured(cfg)
        if not ok:
            return {"ok": False, "skipped": True, "bank_id": cfg.hindsight_bank_id, "reason": reason}

    try:
        async with hindsight_session(client_override, cfg) as client:
            try:
                await client.adelete_bank(cfg.hindsight_bank_id)
            except Exception:
                pass
        created = await ensure_sre_bank(client_override=client_override, settings=cfg)
        return {
            "ok": bool(created.get("ok")),
            "skipped": False,
            "bank_id": cfg.hindsight_bank_id,
            "recreated": True,
        }
    except Exception as exc:
        return {
            "ok": False,
            "skipped": False,
            "bank_id": cfg.hindsight_bank_id,
            "error": f"{type(exc).__name__}: {exc}",
        }
