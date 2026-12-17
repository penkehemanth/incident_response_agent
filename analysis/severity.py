"""Deterministic rule-based incident categorization and severity engine."""

from backend.schemas import IncidentMetrics, LogAnalysisResult, SeverityLevel
from analysis.log_parser import extract_log_signals
from analysis.sanitizer import sanitize_untrusted_text


def classify_category(service: str, description: str, signatures: list[str], sanitized_logs: str) -> str:
    """Determine operational failure domain using deterministic rules."""
    blob = f"{service} {description} {' '.join(signatures)} {sanitized_logs}".lower()
    if any(sig in signatures for sig in ("ConnectionPoolExhausted", "ConnectionAcquisitionTimeout", "DatabaseQueryTimeout")):
        return "Database"
    if "UpstreamDependencyFailure" in signatures or any(k in blob for k in ("upstream", "gateway", "third-party", "external api", "stripe")):
        return "Upstream Dependency"
    if "ExpiredAuthTokenOrCert" in signatures or any(k in blob for k in ("auth", "token", "jwt", "oauth", "certificate", "tls")):
        return "Authentication"
    if "MessageQueueBacklog" in signatures or any(k in blob for k in ("queue", "kafka", "rabbitmq", "consumer", "broker")):
        return "Messaging / Queue"
    if "MemoryLeakOrOOM" in signatures or any(k in blob for k in ("memory leak", "oom", "heap", "gc overhead")):
        return "Compute / Memory"
    if "RateLimitExceeded" in signatures:
        return "Traffic / Rate Limiting"
    return "Application"


def classify_severity(
    metrics: IncidentMetrics,
    http_statuses: list[int],
    signatures: list[str],
    error_lines: list[str],
    description: str,
) -> tuple[SeverityLevel, str]:
    """Compute incident severity strictly from measurable thresholds and rules."""
    reasons: list[str] = []
    combined = f"{description} {' '.join(error_lines)}".lower()

    pool_ratio = None
    if metrics.active_connections is not None and metrics.max_connections:
        pool_ratio = metrics.active_connections / metrics.max_connections

    # CRITICAL checks
    if metrics.error_rate_pct is not None and metrics.error_rate_pct >= 25:
        reasons.append(f"error_rate_pct={metrics.error_rate_pct}% >= 25%")
    if metrics.cpu is not None and metrics.cpu >= 90:
        reasons.append(f"cpu={metrics.cpu}% >= 90%")
    if metrics.memory is not None and metrics.memory >= 92:
        reasons.append(f"memory={metrics.memory}% >= 92%")
    if pool_ratio is not None and pool_ratio >= 0.95:
        reasons.append(f"connection_pool={metrics.active_connections}/{metrics.max_connections} ({pool_ratio:.0%}) >= 95%")
    if metrics.latency_ms is not None and metrics.latency_ms >= 5000:
        reasons.append(f"latency_ms={metrics.latency_ms}ms >= 5000ms")
    if any(code in (500, 502, 503, 504) for code in http_statuses) and any(
        k in combined for k in ("unavailable", "exhausted", "out of memory", "oom", "down", "unreachable", "critical", "timeout")
    ):
        reasons.append(f"5xx outage signature detected (HTTP {', '.join(str(c) for c in http_statuses if c >= 500)})")
    if any(sig in signatures for sig in ("ConnectionPoolExhausted", "MemoryLeakOrOOM", "UpstreamDependencyFailure")) and any(
        code >= 500 for code in http_statuses
    ):
        reasons.append(f"critical error signature(s): {', '.join(signatures)}")

    if reasons:
        return "CRITICAL", "Rule match -> CRITICAL: " + "; ".join(reasons)

    # HIGH checks
    high_reasons: list[str] = []
    if metrics.error_rate_pct is not None and metrics.error_rate_pct >= 10:
        high_reasons.append(f"error_rate_pct={metrics.error_rate_pct}% >= 10%")
    if metrics.cpu is not None and metrics.cpu >= 80:
        high_reasons.append(f"cpu={metrics.cpu}% >= 80%")
    if metrics.memory is not None and metrics.memory >= 82:
        high_reasons.append(f"memory={metrics.memory}% >= 82%")
    if pool_ratio is not None and pool_ratio >= 0.80:
        high_reasons.append(f"connection_pool={pool_ratio:.0%} >= 80%")
    if metrics.latency_ms is not None and metrics.latency_ms >= 2000:
        high_reasons.append(f"latency_ms={metrics.latency_ms}ms >= 2000ms")
    if any(code >= 500 or code in (401, 403, 429) for code in http_statuses) or signatures:
        high_reasons.append("service-degrading HTTP error codes or known failure signatures present")

    if high_reasons:
        return "HIGH", "Rule match -> HIGH: " + "; ".join(high_reasons)

    # MEDIUM checks
    med_reasons: list[str] = []
    if metrics.cpu is not None and metrics.cpu >= 65:
        med_reasons.append(f"cpu={metrics.cpu}% >= 65%")
    if metrics.memory is not None and metrics.memory >= 70:
        med_reasons.append(f"memory={metrics.memory}% >= 70%")
    if metrics.latency_ms is not None and metrics.latency_ms >= 800:
        med_reasons.append(f"latency_ms={metrics.latency_ms}ms >= 800ms")
    if error_lines:
        med_reasons.append(f"{len(error_lines)} error log entry/entries observed")

    if med_reasons:
        return "MEDIUM", "Rule match -> MEDIUM: " + "; ".join(med_reasons)

    return "LOW", "Rule match -> LOW: no critical thresholds breached and no severe error signatures"


def analyze_incident_logs(
    service: str,
    description: str,
    raw_logs: str,
    metrics: IncidentMetrics,
) -> LogAnalysisResult:
    """Run full sanitization, parsing, symptom extraction, and deterministic triage."""
    sanitization = sanitize_untrusted_text(raw_logs)
    desc_sanitization = sanitize_untrusted_text(description)
    signals = extract_log_signals(sanitization.sanitized_text, desc_sanitization.sanitized_text)

    severity, rationale = classify_severity(
        metrics=metrics,
        http_statuses=signals["http_statuses"],
        signatures=signals["error_signatures"],
        error_lines=signals["error_lines"],
        description=desc_sanitization.sanitized_text,
    )
    category = classify_category(
        service=service,
        description=desc_sanitization.sanitized_text,
        signatures=signals["error_signatures"],
        sanitized_logs=sanitization.sanitized_text,
    )

    return LogAnalysisResult(
        sanitized_logs=sanitization.sanitized_text,
        redacted_secret_count=sanitization.redacted_count + desc_sanitization.redacted_count,
        redacted_types=list(dict.fromkeys(sanitization.redacted_types + desc_sanitization.redacted_types)),
        injection_detected=sanitization.injection_detected or desc_sanitization.injection_detected,
        injection_indicators=list(dict.fromkeys(sanitization.injection_indicators + desc_sanitization.injection_indicators)),
        parsed_entries=signals["parsed_entries"],
        error_lines=signals["error_lines"],
        warning_lines=signals["warning_lines"],
        http_statuses=signals["http_statuses"],
        error_signatures=signals["error_signatures"],
        symptoms=signals["symptoms"],
        category=category,
        severity=severity,
        severity_rationale=rationale,
    )
