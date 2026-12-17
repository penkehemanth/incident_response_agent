"""Normalize raw text, JSON, or CSV incident logs and extract structured signals."""

import csv
import io
import json
import re


_SIGNATURE_RULES: list[tuple[str, re.Pattern[str], str]] = [
    ("ConnectionPoolExhausted", re.compile(r"connection\s+pool\s+exhausted|max\s+pool\s+size|too\s+many\s+connections|active\s+connections:\s*\d+/\d+", re.IGNORECASE), "Database connection pool exhaustion"),
    ("ConnectionAcquisitionTimeout", re.compile(r"connection\s+(?:acquisition\s+)?timeout|database\s+connection\s+timeout|failed\s+to\s+acquire\s+connection", re.IGNORECASE), "Database connection acquisition timeout"),
    ("UpstreamDependencyFailure", re.compile(r"upstream\s+(?:gateway|provider|service|dependency)\s+(?:unavailable|timeout|unreachable|502|503|504)|econnrefused.*payment-gateway|stripe-proxy", re.IGNORECASE), "Upstream dependency unavailable or timing out"),
    ("ExpiredAuthTokenOrCert", re.compile(r"expired\s+(?:access\s+)?token|jwt\s+expired|token\s+validation\s+failed|invalid\s+signing\s+key|certificate\s+has\s+expired|x509", re.IGNORECASE), "Expired authentication token, signing key, or TLS certificate"),
    ("DatabaseQueryTimeout", re.compile(r"query\s+timeout|statement\s+timeout|lock\s+wait\s+timeout|deadlock\s+found|slow\s+query", re.IGNORECASE), "Slow database query or table lock contention"),
    ("MessageQueueBacklog", re.compile(r"queue\s+backlog|consumer\s+lag|broker\s+unreachable|dlq|dead\s+letter\s+queue|rabbitmq|kafka\s+lag", re.IGNORECASE), "Message queue backlog or consumer lag"),
    ("MemoryLeakOrOOM", re.compile(r"out\s+of\s+memory|oomkilled|heap\s+space|gc\s+overhead|memory\s+leak|memory\s+usage\s+exceeded", re.IGNORECASE), "Memory leak or heap exhaustion (OOM)"),
    ("RateLimitExceeded", re.compile(r"rate\s+limit\s+exceeded|too\s+many\s+requests|http\s*(?:status)?[:\s]*429", re.IGNORECASE), "API rate limiting / request throttling"),
]

_HTTP_STATUS_RE = re.compile(r"\b(?:http(?:\s+status)?[:\s/]*|status[=:\s]+)(\d{3})\b", re.IGNORECASE)


def normalize_uploaded_logs(raw_content: str, filename: str = "") -> list[str]:
    """Convert raw text, JSON, or CSV log payloads into normalized log lines."""
    content = (raw_content or "").strip()
    if not content:
        return []

    lower_name = filename.lower()

    # Try JSON array or NDJSON lines
    if lower_name.endswith(".json") or content.startswith("[") or content.startswith("{"):
        try:
            parsed = json.loads(content)
            if isinstance(parsed, list):
                return [_format_json_log_entry(item) for item in parsed]
            if isinstance(parsed, dict):
                if isinstance(parsed.get("logs"), list):
                    return [_format_json_log_entry(item) for item in parsed["logs"]]
                return [_format_json_log_entry(parsed)]
        except json.JSONDecodeError:
            pass

    # Try CSV
    if lower_name.endswith(".csv") or ("," in content.splitlines()[0] and "message" in content.splitlines()[0].lower()):
        try:
            reader = csv.DictReader(io.StringIO(content))
            if reader.fieldnames:
                lines: list[str] = []
                for row in reader:
                    ts = row.get("timestamp") or row.get("time") or ""
                    lvl = row.get("level") or row.get("severity") or "INFO"
                    svc = row.get("service") or ""
                    msg = row.get("message") or row.get("error") or row.get("log") or " ".join(
                        f"{k}={v}" for k, v in row.items() if v
                    )
                    prefix = " ".join(part for part in [ts, f"[{lvl}]", svc] if part)
                    lines.append(f"{prefix} {msg}".strip())
                if lines:
                    return lines
        except csv.Error:
            pass

    return [line.strip() for line in content.splitlines() if line.strip()]


def _format_json_log_entry(item: object) -> str:
    """Render a JSON object or primitive into a readable normalized log line."""
    if isinstance(item, dict):
        ts = item.get("timestamp") or item.get("ts") or ""
        lvl = item.get("level") or item.get("severity") or ""
        msg = item.get("message") or item.get("error") or item.get("msg") or json.dumps(item)
        status = item.get("status") or item.get("http_status")
        parts = [str(ts).strip(), f"[{lvl}]" if lvl else "", f"HTTP {status}" if status else "", str(msg)]
        return " ".join(p for p in parts if p).strip()
    return str(item).strip()


def extract_log_signals(log_text: str, description: str = "") -> dict[str, list]:
    """Parse sanitized log entries into errors, warnings, HTTP codes, signatures, and symptoms."""
    entries = [line.strip() for line in (log_text or "").splitlines() if line.strip()]
    combined_text = "\n".join(entries + ([description] if description else []))

    error_lines = [
        line for line in entries
        if re.search(r"\b(error|fatal|critical|exception|fail(?:ed|ure)?|timeout|exhausted|503|502|500|oom)\b", line, re.IGNORECASE)
    ]
    warning_lines = [
        line for line in entries
        if re.search(r"\b(warn(?:ing)?|degraded|retry|slow|lag|high\s+usage)\b", line, re.IGNORECASE)
        and line not in error_lines
    ]

    http_statuses: list[int] = []
    for match in _HTTP_STATUS_RE.finditer(combined_text):
        code = int(match.group(1))
        if 100 <= code <= 599 and code not in http_statuses:
            http_statuses.append(code)

    # Also detect standalone 503/502/500/504/401/429 tokens if preceded by space/colon
    for code_str in re.findall(r"\b(500|502|503|504|401|403|429)\b", combined_text):
        code = int(code_str)
        if code not in http_statuses:
            http_statuses.append(code)

    error_signatures: list[str] = []
    symptoms: list[str] = []

    for sig_name, pattern, symptom_label in _SIGNATURE_RULES:
        if pattern.search(combined_text):
            error_signatures.append(sig_name)
            symptoms.append(symptom_label)

    for code in http_statuses:
        if code >= 500:
            symptoms.append(f"HTTP {code} server error responses")
        elif code == 401 or code == 403:
            symptoms.append(f"HTTP {code} authorization failures")
        elif code == 429:
            symptoms.append("HTTP 429 rate-limit throttling")

    if not symptoms and error_lines:
        symptoms.append(error_lines[0][:140])
    elif not symptoms and description:
        symptoms.append(description[:140])

    return {
        "parsed_entries": entries,
        "error_lines": error_lines,
        "warning_lines": warning_lines,
        "http_statuses": http_statuses,
        "error_signatures": error_signatures,
        "symptoms": list(dict.fromkeys(symptoms)),
    }
