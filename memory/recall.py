"""Hindsight historical incident recall and structured evidence parsing."""

from dataclasses import dataclass, field
import re
from typing import Any

from backend.config import Settings, get_settings
from backend.database import get_connection, utc_now_iso
from backend.schemas import HistoricalMatch
from memory.hindsight_client import hindsight_session, is_hindsight_configured


@dataclass
class RecallOutcome:
    """Result of querying Hindsight for similar historical incidents."""

    status: str  # "connected_matches" | "connected_no_matches" | "unconfigured" | "unavailable_error"
    matches: list[HistoricalMatch] = field(default_factory=list)
    query_used: str = ""
    error: str | None = None


def build_recall_query(
    *,
    service: str,
    environment: str,
    category: str,
    description: str,
    symptoms: list[str],
    error_signatures: list[str],
    error_lines: list[str],
) -> str:
    """Construct a dense semantic + keyword query for Hindsight TEMPR retrieval."""
    parts = [
        f"Service: {service}",
        f"Environment: {environment}",
        f"Category: {category}",
        f"Description: {description}",
    ]
    if symptoms:
        parts.append(f"Symptoms: {'; '.join(symptoms[:6])}")
    if error_signatures:
        parts.append(f"Error Signatures: {', '.join(error_signatures)}")
    if error_lines:
        parts.append(f"Errors: {' | '.join(error_lines[:3])}")
    return "\n".join(parts)


def _extract_field(text: str, label: str) -> str:
    match = re.search(rf"^{re.escape(label)}:\s*(.+)$", text, re.IGNORECASE | re.MULTILINE)
    return match.group(1).strip() if match else ""


def _parse_recall_result(item: Any) -> HistoricalMatch:
    """Normalize a Hindsight RecallResult object or dict into HistoricalMatch."""
    if isinstance(item, dict):
        mem_id = str(item.get("id", ""))
        doc_id = item.get("document_id")
        text = str(item.get("text", ""))
        context = item.get("context")
        tags = [str(t) for t in (item.get("tags") or [])]
        metadata = {str(k): str(v) for k, v in (item.get("metadata") or {}).items()}
        scores = item.get("scores")
    else:
        mem_id = str(getattr(item, "id", "") or "")
        doc_id = getattr(item, "document_id", None)
        text = str(getattr(item, "text", "") or "")
        context = getattr(item, "context", None)
        tags = [str(t) for t in (getattr(item, "tags", None) or [])]
        raw_meta = getattr(item, "metadata", None) or {}
        metadata = {str(k): str(v) for k, v in raw_meta.items()} if isinstance(raw_meta, dict) else {}
        scores = getattr(item, "scores", None)

    incident_id = metadata.get("incident_id") or _extract_field(text, "Incident ID")
    if not incident_id and doc_id and str(doc_id).startswith("postmortem-"):
        incident_id = str(doc_id).replace("postmortem-", "", 1)
    if not incident_id:
        m = re.search(r"\b(INC-\d+)\b", text)
        if m:
            incident_id = m.group(1)

    service = metadata.get("service") or _extract_field(text, "Service")
    environment = metadata.get("environment") or _extract_field(text, "Environment")
    root_cause = metadata.get("root_cause") or _extract_field(text, "Verified Root Cause")
    runbook_id = metadata.get("runbook_id") or _extract_field(text, "Runbook Used")
    outcome = metadata.get("outcome") or _extract_field(text, "Outcome")

    failed_raw = metadata.get("failed_attempts") or _extract_field(text, "Failed Attempts (DO NOT REPEAT)")
    failed_attempts: list[str] = []
    if failed_raw and failed_raw.lower() != "none recorded":
        failed_attempts = [p.strip() for p in re.split(r"\||,", failed_raw) if p.strip()]

    score_val: float | None = None
    if isinstance(scores, dict):
        for key in ("combined", "rerank", "score", "similarity"):
            if key in scores and isinstance(scores[key], (int, float)):
                score_val = float(scores[key])
                break
        if score_val is None:
            numeric_vals = [float(v) for v in scores.values() if isinstance(v, (int, float))]
            if numeric_vals:
                score_val = max(numeric_vals)

    return HistoricalMatch(
        memory_id=mem_id,
        document_id=str(doc_id) if doc_id else None,
        source_incident_id=incident_id,
        service=service,
        environment=environment,
        text=text,
        context=str(context) if context else None,
        tags=tags,
        metadata=metadata,
        relevance_score=round(score_val, 4) if score_val is not None else None,
        outcome=outcome,
        runbook_id=runbook_id,
        root_cause=root_cause,
        failed_attempts=failed_attempts,
    )


async def recall_similar_incidents(
    query: str,
    *,
    budget: str = "high",
    max_results: int = 5,
    db_path: str | None = None,
    client_override: Any | None = None,
    settings: Settings | None = None,
) -> RecallOutcome:
    """Query Hindsight for similar historical incidents and increment recall telemetry."""
    cfg = settings or get_settings()
    if client_override is None:
        ok, reason = is_hindsight_configured(cfg)
        if not ok:
            return RecallOutcome(status="unconfigured", query_used=query, error=reason)

    try:
        async with hindsight_session(client_override, cfg) as client:
            resp = await client.arecall(
                bank_id=cfg.hindsight_bank_id,
                query=query,
                budget=budget,
                max_tokens=4096,
                include_entities=True,
                include_chunks=True,
            )
        raw_results = getattr(resp, "results", None) or []
        matches = [_parse_recall_result(item) for item in raw_results[:max_results]]

        # Deduplicate by source_incident_id when multiple fact fragments return from same incident
        deduped: list[HistoricalMatch] = []
        seen_keys: set[str] = set()
        for m in matches:
            key = m.source_incident_id or m.memory_id or m.text[:80]
            if key not in seen_keys:
                seen_keys.add(key)
                deduped.append(m)

        # Update recall telemetry in SQLite for known retained incidents
        recalled_ids = [m.source_incident_id for m in deduped if m.source_incident_id]
        if recalled_ids and db_path is not False:
            now = utc_now_iso()
            with get_connection(db_path) as conn:
                for inc_id in recalled_ids:
                    conn.execute(
                        """
                        UPDATE memory_records
                        SET recall_count = recall_count + 1,
                            last_recalled_at = ?
                        WHERE incident_id = ?
                        """,
                        (now, inc_id),
                    )

        return RecallOutcome(
            status="connected_matches" if deduped else "connected_no_matches",
            matches=deduped,
            query_used=query,
        )
    except Exception as exc:
        err_str = str(exc)
        if "404" in err_str or "not found" in err_str.lower() or "NotFound" in type(exc).__name__:
            return RecallOutcome(
                status="connected_no_matches",
                matches=[],
                query_used=query,
            )
        return RecallOutcome(
            status="unavailable_error",
            query_used=query,
            error=f"{type(exc).__name__}: {exc}",
        )
