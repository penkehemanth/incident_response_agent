"""Single orchestrated Incident Response & Learning Agent coordinating all stages."""

import json
from typing import Any

from agent.diagnosis import generate_diagnosis
from agent.response_planner import persist_remediation_plan
from analysis.severity import analyze_incident_logs
from backend.config import Settings
from backend.database import get_connection, record_audit, utc_now_iso
from backend.schemas import IncidentMetrics, LogAnalysisResult
from memory.recall import build_recall_query, recall_similar_incidents
from memory.reflect import reflect_on_incident


def run_deterministic_analysis(incident_id: str, *, db_path: str | None = None) -> dict[str, Any]:
    """Execute log sanitization, parsing, and rule-based severity triage on an incident."""
    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
        if row is None:
            raise KeyError(f"Incident {incident_id} not found")
        incident = dict(row)

    metrics = IncidentMetrics(**json.loads(incident["metrics_json"] or "{}"))
    analysis = analyze_incident_logs(
        service=incident["service"],
        description=incident["description"],
        raw_logs=incident["raw_logs"],
        metrics=metrics,
    )

    now = utc_now_iso()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            UPDATE incidents
            SET sanitized_logs = ?,
                redacted_secret_count = ?,
                injection_detected = ?,
                category = ?,
                severity = ?,
                severity_rationale = ?,
                symptoms_json = ?,
                error_signatures_json = ?,
                status = CASE WHEN status = 'OPEN' THEN 'ANALYZED' ELSE status END,
                updated_at = ?
            WHERE id = ?
            """,
            (
                analysis.sanitized_logs,
                analysis.redacted_secret_count,
                1 if analysis.injection_detected else 0,
                analysis.category,
                analysis.severity,
                analysis.severity_rationale,
                json.dumps(analysis.symptoms),
                json.dumps(analysis.error_signatures),
                now,
                incident_id,
            ),
        )
        record_audit(
            conn,
            incident_id,
            "analysis_engine",
            "LOGS_ANALYZED",
            {
                "category": analysis.category,
                "severity": analysis.severity,
                "symptoms": analysis.symptoms,
                "signatures": analysis.error_signatures,
                "redacted_secrets": analysis.redacted_secret_count,
                "injection_detected": analysis.injection_detected,
            },
        )

    return {
        "incident_id": incident_id,
        "analysis": analysis.model_dump(),
    }


async def run_full_investigation(
    incident_id: str,
    *,
    db_path: str | None = None,
    settings: Settings | None = None,
    hindsight_client_override: Any | None = None,
    groq_client_override: Any | None = None,
) -> dict[str, Any]:
    """Run Intake Analysis -> Hindsight Recall & Reflect -> Groq Diagnosis -> Safe Plan."""
    # Step 1: Ensure deterministic analysis is up to date
    analysis_out = run_deterministic_analysis(incident_id, db_path=db_path)
    analysis = LogAnalysisResult(**analysis_out["analysis"])

    with get_connection(db_path) as conn:
        row = conn.execute("SELECT * FROM incidents WHERE id = ?", (incident_id,)).fetchone()
        if row is None:
            raise KeyError(f"Incident {incident_id} not found")
        incident = dict(row)

    metrics = IncidentMetrics(**json.loads(incident["metrics_json"] or "{}"))

    # Step 2: Query Hindsight Recall
    recall_query = build_recall_query(
        service=incident["service"],
        environment=incident.get("environment", "production"),
        category=analysis.category,
        description=incident["description"],
        symptoms=analysis.symptoms,
        error_signatures=analysis.error_signatures,
        error_lines=analysis.error_lines,
    )
    recall_outcome = await recall_similar_incidents(
        recall_query,
        budget="high",
        max_results=5,
        db_path=db_path,
        client_override=hindsight_client_override,
        settings=settings,
    )

    # Step 3: Query Hindsight Reflect when Hindsight returned matches (or is connected)
    reflect_summary = ""
    if recall_outcome.matches:
        reflect_prompt = (
            f"We have a new {analysis.severity} incident in {incident['service']} ({incident.get('environment', 'production')}): "
            f"{incident['description']}. Symptoms: {', '.join(analysis.symptoms)}. "
            f"Which historical root causes, winning runbooks, and previously failed fixes should the engineer know?"
        )
        reflect_out = await reflect_on_incident(
            reflect_prompt,
            budget="low",
            client_override=hindsight_client_override,
            settings=settings,
        )
        reflect_summary = reflect_out.summary

    # Step 4: Comparative Diagnosis via Groq (with deterministic fallback)
    diagnosis = await generate_diagnosis(
        incident=incident,
        analysis=analysis,
        metrics=metrics,
        hindsight_matches=recall_outcome.matches,
        reflect_summary=reflect_summary,
        hindsight_status=recall_outcome.status,
        settings=settings,
        groq_client_override=groq_client_override,
    )

    # Step 5: Persist investigation & Pending Approval remediations
    now = utc_now_iso()
    with get_connection(db_path) as conn:
        conn.execute(
            """
            INSERT INTO investigations (
                incident_id, observed_facts_json, hindsight_matches_json,
                hindsight_reflect_summary, hindsight_status, ai_diagnosis_json, created_at
            )
            VALUES (?, ?, ?, ?, ?, ?, ?)
            """,
            (
                incident_id,
                json.dumps(diagnosis.observed_facts),
                json.dumps([m.model_dump() for m in recall_outcome.matches]),
                reflect_summary,
                recall_outcome.status,
                diagnosis.model_dump_json(),
                now,
            ),
        )
        conn.execute(
            "UPDATE incidents SET status = 'PENDING_APPROVAL', updated_at = ? WHERE id = ?",
            (now, incident_id),
        )
        record_audit(
            conn,
            incident_id,
            "incident_agent",
            "INVESTIGATION_COMPLETED",
            {
                "hindsight_status": recall_outcome.status,
                "hindsight_match_count": len(recall_outcome.matches),
                "matched_incident_ids": diagnosis.historical_matches,
                "memory_assisted": diagnosis.memory_assisted,
                "llm_provider": diagnosis.llm_provider,
                "llm_model": diagnosis.llm_model,
                "fallback_used": diagnosis.fallback_used,
            },
        )

    remediations = persist_remediation_plan(incident_id, diagnosis, db_path=db_path)

    return {
        "incident_id": incident_id,
        "hindsight_status": recall_outcome.status,
        "hindsight_error": recall_outcome.error,
        "hindsight_matches": [m.model_dump() for m in recall_outcome.matches],
        "hindsight_reflect_summary": reflect_summary,
        "diagnosis": diagnosis.model_dump(),
        "remediations": [r.model_dump() for r in remediations],
    }
