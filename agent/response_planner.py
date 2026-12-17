"""Persist and load ranked remediation proposals requiring explicit human approval."""

import json
from typing import Any

from backend.database import get_connection, record_audit, utc_now_iso
from backend.schemas import DiagnosisReport, RemediationRecord


def persist_remediation_plan(
    incident_id: str,
    diagnosis: DiagnosisReport,
    *,
    db_path: str | None = None,
) -> list[RemediationRecord]:
    """Create Pending Approval remediation records from a diagnosis report."""
    now = utc_now_iso()
    created: list[RemediationRecord] = []

    with get_connection(db_path) as conn:
        # Clear unapproved/proposed items from prior investigation runs of this incident
        conn.execute(
            "DELETE FROM remediations WHERE incident_id = ? AND status IN ('Proposed', 'Pending Approval')",
            (incident_id,),
        )
        existing_count = conn.execute(
            "SELECT COUNT(*) AS cnt FROM remediations WHERE incident_id = ?",
            (incident_id,),
        ).fetchone()["cnt"]

        for idx, step in enumerate(diagnosis.ranked_remediation_steps, start=1):
            rem_id = f"REM-{incident_id}-{existing_count + idx}"
            conn.execute(
                """
                INSERT INTO remediations (
                    id, incident_id, rank, runbook_id, runbook_version, action_title,
                    action_description, rationale, supporting_incident_id, historical_outcome,
                    risk_level, expected_impact, verification_steps_json, rollback_procedure,
                    simulation_key, status, created_at, updated_at
                )
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'Pending Approval', ?, ?)
                """,
                (
                    rem_id,
                    incident_id,
                    step.rank,
                    step.runbook_id,
                    step.runbook_version,
                    step.action_title,
                    step.action_description,
                    step.rationale,
                    step.supporting_incident_id,
                    step.historical_outcome,
                    step.risk_level,
                    step.expected_impact,
                    json.dumps(step.verification_steps),
                    step.rollback_procedure,
                    step.simulation_key,
                    now,
                    now,
                ),
            )
            created.append(
                RemediationRecord(
                    id=rem_id,
                    incident_id=incident_id,
                    rank=step.rank,
                    runbook_id=step.runbook_id,
                    runbook_version=step.runbook_version,
                    action_title=step.action_title,
                    action_description=step.action_description,
                    rationale=step.rationale,
                    supporting_incident_id=step.supporting_incident_id,
                    historical_outcome=step.historical_outcome,
                    risk_level=step.risk_level,
                    expected_impact=step.expected_impact,
                    verification_steps=step.verification_steps,
                    rollback_procedure=step.rollback_procedure,
                    simulation_key=step.simulation_key,
                    status="Pending Approval",
                    created_at=now,
                    updated_at=now,
                )
            )

        record_audit(
            conn,
            incident_id,
            "response_planner",
            "REMEDIATIONS_PROPOSED",
            {"count": len(created), "remediation_ids": [r.id for r in created]},
        )

    return created


def row_to_remediation(row: Any) -> RemediationRecord:
    """Convert SQLite remediation row into RemediationRecord schema."""
    return RemediationRecord(
        id=row["id"],
        incident_id=row["incident_id"],
        rank=row["rank"],
        runbook_id=row["runbook_id"],
        runbook_version=row["runbook_version"],
        action_title=row["action_title"],
        action_description=row["action_description"],
        rationale=row["rationale"],
        supporting_incident_id=row["supporting_incident_id"],
        historical_outcome=row["historical_outcome"],
        risk_level=row["risk_level"],
        expected_impact=row["expected_impact"],
        verification_steps=json.loads(row["verification_steps_json"] or "[]"),
        rollback_procedure=row["rollback_procedure"],
        simulation_key=row["simulation_key"],
        status=row["status"],
        approved_by=row["approved_by"],
        approved_at=row["approved_at"],
        rejection_reason=row["rejection_reason"],
        simulation_result=json.loads(row["simulation_result_json"]) if row["simulation_result_json"] else None,
        verification_result=json.loads(row["verification_result_json"]) if row["verification_result_json"] else None,
        created_at=row["created_at"],
        updated_at=row["updated_at"],
    )
