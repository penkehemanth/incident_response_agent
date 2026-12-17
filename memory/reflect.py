"""Hindsight Reflect integration for cross-incident operational synthesis."""

from dataclasses import dataclass
from typing import Any

from backend.config import Settings, get_settings
from memory.hindsight_client import hindsight_session, is_hindsight_configured


@dataclass
class ReflectOutcome:
    """Result of calling Hindsight Reflect over accumulated incident memories."""

    status: str  # "ok" | "empty" | "unconfigured" | "error"
    summary: str = ""
    error: str | None = None


async def reflect_on_incident(
    query: str,
    *,
    context: str | None = None,
    budget: str = "low",
    client_override: Any | None = None,
    settings: Settings | None = None,
) -> ReflectOutcome:
    """Ask Hindsight Reflect to synthesize lessons, winning runbooks, and pitfalls."""
    cfg = settings or get_settings()
    if client_override is None:
        ok, reason = is_hindsight_configured(cfg)
        if not ok:
            return ReflectOutcome(status="unconfigured", error=reason)

    try:
        async with hindsight_session(client_override, cfg) as client:
            resp = await client.areflect(
                bank_id=cfg.hindsight_bank_id,
                query=query,
                budget=budget,
                context=context or "SRE incident triage and historical runbook comparison",
                include_facts=True,
            )
        text = (getattr(resp, "text", None) or "").strip()
        if not text:
            return ReflectOutcome(status="empty", summary="")
        return ReflectOutcome(status="ok", summary=text)
    except Exception as exc:
        return ReflectOutcome(
            status="error",
            error=f"{type(exc).__name__}: {exc}",
        )
