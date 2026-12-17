"""Pydantic schemas for IncidentIQ Real live monitoring, remediation, and memory."""

from typing import Any, Literal
from pydantic import BaseModel, Field


SeverityLevel = Literal["CRITICAL", "HIGH", "MEDIUM", "LOW"]
RemediationStatus = Literal[
    "Proposed",
    "Pending Approval",
    "Approved",
    "Rejected",
    "Simulated",
    "Executed",
    "Verified",
    "Failed",
]
OutcomeStatus = Literal["RESOLVED", "PARTIAL", "UNRESOLVED"]


class IncidentMetrics(BaseModel):
    cpu: float | None = Field(default=None, ge=0, le=100)
    memory: float | None = Field(default=None, ge=0, le=100)
    latency_ms: float | None = Field(default=None, ge=0)
    error_rate_pct: float | None = Field(default=None, ge=0, le=100)
    active_connections: int | None = Field(default=None, ge=0)
    max_connections: int | None = Field(default=None, ge=1)


class TargetCreateRequest(BaseModel):
    target_id: str | None = None
    name: str = Field(..., min_length=2, max_length=120)
    service: str = Field(..., min_length=2, max_length=100)
    environment: str = Field(default="production", max_length=50)
    health_url: str = Field(..., min_length=8, max_length=500)
    log_file_path: str | None = Field(default=None, max_length=500)
    remediation_map: dict[str, str] = Field(default_factory=dict)


class IncidentCreateRequest(BaseModel):
    incident_id: str | None = None
    target_id: str | None = None
    title: str = Field(..., min_length=3, max_length=200)
    service: str = Field(..., min_length=2, max_length=100)
    environment: str = Field(default="production", max_length=50)
    description: str = Field(..., min_length=5, max_length=4000)
    logs: str | list[str] = Field(default="")
    metrics: IncidentMetrics = Field(default_factory=IncidentMetrics)
    is_synthetic: bool = False
    auto_investigate: bool = True


class LogAnalysisResult(BaseModel):
    sanitized_logs: str
    redacted_secret_count: int
    redacted_types: list[str] = Field(default_factory=list)
    injection_detected: bool
    injection_indicators: list[str] = Field(default_factory=list)
    parsed_entries: list[str] = Field(default_factory=list)
    error_lines: list[str] = Field(default_factory=list)
    warning_lines: list[str] = Field(default_factory=list)
    http_statuses: list[int] = Field(default_factory=list)
    error_signatures: list[str] = Field(default_factory=list)
    symptoms: list[str] = Field(default_factory=list)
    category: str
    severity: SeverityLevel
    severity_rationale: str


class HistoricalMatch(BaseModel):
    memory_id: str = ""
    document_id: str | None = None
    source_incident_id: str = ""
    service: str = ""
    environment: str = ""
    text: str
    context: str | None = None
    tags: list[str] = Field(default_factory=list)
    metadata: dict[str, str] = Field(default_factory=dict)
    relevance_score: float | None = None
    outcome: str = ""
    runbook_id: str = ""
    root_cause: str = ""
    failed_attempts: list[str] = Field(default_factory=list)


class RootCauseHypothesis(BaseModel):
    cause: str
    status: Literal["UNVERIFIED_HYPOTHESIS"] = "UNVERIFIED_HYPOTHESIS"
    confidence_estimate: float = Field(ge=0.0, le=1.0)
    supporting_observations: list[str] = Field(default_factory=list)
    supporting_historical_incidents: list[str] = Field(default_factory=list)
    environment_match_note: str = ""


class RankedRemediationStep(BaseModel):
    rank: int = Field(ge=1)
    runbook_id: str
    runbook_version: str = "v1.0"
    action_title: str
    action_description: str
    rationale: str
    supporting_incident_id: str | None = None
    historical_outcome: Literal["verified_success", "previous_failure", "mixed", "none"] = "none"
    risk_level: Literal["LOW", "MEDIUM", "HIGH"] = "MEDIUM"
    expected_impact: str
    verification_steps: list[str] = Field(default_factory=list)
    rollback_procedure: str
    simulation_key: str = "simulate_diagnostic_health_check"


class FailedFixWarning(BaseModel):
    incident_id: str
    attempted_fix: str
    why_it_failed: str


class DiagnosisReport(BaseModel):
    incident_summary: str
    severity: SeverityLevel
    observed_facts: list[str] = Field(default_factory=list)
    probable_root_causes: list[RootCauseHypothesis] = Field(default_factory=list)
    supporting_evidence: list[str] = Field(default_factory=list)
    historical_matches: list[str] = Field(default_factory=list)
    similarity_explanation: str
    environment_compatibility: str
    recommended_investigations: list[str] = Field(default_factory=list)
    ranked_remediation_steps: list[RankedRemediationStep] = Field(default_factory=list)
    previously_failed_fixes: list[FailedFixWarning] = Field(default_factory=list)
    risk_assessment: str
    confidence_level: float = Field(ge=0.0, le=1.0)
    confidence_note: str = "Model estimate only (not a calibrated probability); engineer verification required."
    missing_information: list[str] = Field(default_factory=list)
    human_approval_required: bool = True
    memory_assisted: bool = False
    llm_provider: str = "groq"
    llm_model: str = ""
    fallback_used: bool = False
    fallback_reason: str | None = None


class RemediationRecord(BaseModel):
    id: str
    incident_id: str
    rank: int
    runbook_id: str
    runbook_version: str
    action_title: str
    action_description: str
    rationale: str
    supporting_incident_id: str | None = None
    historical_outcome: str
    risk_level: str
    expected_impact: str
    verification_steps: list[str] = Field(default_factory=list)
    rollback_procedure: str
    simulation_key: str
    status: RemediationStatus
    approved_by: str | None = None
    approved_at: str | None = None
    rejection_reason: str | None = None
    simulation_result: dict[str, Any] | None = None
    verification_result: dict[str, Any] | None = None
    created_at: str
    updated_at: str


class ApprovalRequest(BaseModel):
    remediation_id: str
    decision: Literal["APPROVE", "REJECT"]
    actor: str = Field(..., min_length=2, max_length=100)
    reason: str = Field(default="", max_length=1000)


class ExecuteActionRequest(BaseModel):
    remediation_id: str
    actor: str = Field(..., min_length=2, max_length=100)
    custom_webhook_url: str | None = Field(default=None, max_length=500)
    rotate_log_if_applicable: bool = False


class VerifyOutcomeRequest(BaseModel):
    remediation_id: str
    actor: str = Field(..., min_length=2, max_length=100)
    passed: bool | None = None
    verification_notes: str = Field(default="", max_length=1000)


class PostMortemRequest(BaseModel):
    actual_root_cause: str = Field(..., min_length=5, max_length=1000)
    ai_hypothesis_matched: bool = True
    investigation_performed: str = Field(..., min_length=5, max_length=2000)
    resolution_steps: list[str] = Field(default_factory=list)
    successful_remediation: str = Field(..., min_length=3, max_length=1000)
    failed_attempts: list[str] = Field(default_factory=list)
    runbook_used: str = Field(..., min_length=2, max_length=120)
    runbook_version: str = Field(default="v1.0", max_length=30)
    recovery_time_minutes: int = Field(..., ge=1, le=10080)
    outcome: OutcomeStatus = "RESOLVED"
    recurred: bool = False
    engineer_feedback: str = Field(default="", max_length=2000)
    lessons_learned: str = Field(..., min_length=5, max_length=2000)
    verified_by: str = Field(..., min_length=2, max_length=100)


class MemoryQueryRequest(BaseModel):
    query: str = Field(..., min_length=3, max_length=1000)
    service: str | None = None
    budget: Literal["low", "mid", "high"] = "high"


class RetainTestRequest(BaseModel):
    incident_id: str
    service: str
    environment: str = "production"
    symptoms: list[str]
    root_cause: str
    resolution: str
    failed_attempts: list[str] = Field(default_factory=list)
    runbook: str
    outcome: str = "RESOLVED"
    recovery_time_minutes: int = 10
    lessons_learned: str = ""
