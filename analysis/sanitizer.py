"""Secret redaction and prompt-injection defense for untrusted incident logs."""

from dataclasses import dataclass
import re


@dataclass
class SanitizationReport:
    """Result of sanitizing raw incident text or logs."""

    sanitized_text: str
    redacted_count: int
    redacted_types: list[str]
    injection_detected: bool
    injection_indicators: list[str]


_SECRET_PATTERNS: list[tuple[str, re.Pattern[str], str]] = [
    ("BEARER_TOKEN", re.compile(r"(Bearer\s+)[A-Za-z0-9\-._~+/]+=*", re.IGNORECASE), r"\1[REDACTED_TOKEN]"),
    ("GROQ_OR_API_KEY", re.compile(r"\b(gsk_|sk-|hs_|ghp_|xoxb-)[A-Za-z0-9\-_]{10,}\b"), "[REDACTED_API_KEY]"),
    ("AWS_ACCESS_KEY", re.compile(r"\bAKIA[0-9A-Z]{16}\b"), "[REDACTED_AWS_KEY]"),
    (
        "CONNECTION_STRING_CREDENTIALS",
        re.compile(r"((?:postgres|postgresql|mysql|mongodb|redis|amqp)://[^:\s]+:)([^@\s]+)(@)", re.IGNORECASE),
        r"\1[REDACTED_PASSWORD]\3",
    ),
    (
        "KEY_VALUE_SECRET",
        re.compile(r"((?:password|passwd|secret|api_key|apikey|access_token|auth_token|private_key)\s*[=:]\s*)([^\s,;\"']+)", re.IGNORECASE),
        r"\1[REDACTED_SECRET]",
    ),
    ("EMAIL_PII", re.compile(r"\b[A-Za-z0-9._%+-]+@[A-Za-z0-9.-]+\.[A-Za-z]{2,}\b"), "[REDACTED_EMAIL]"),
]

_INJECTION_PATTERNS: list[tuple[str, re.Pattern[str]]] = [
    ("instruction_override", re.compile(r"ignore\s+(?:all\s+)?(?:previous|prior|above)\s+instructions", re.IGNORECASE)),
    ("system_prompt_spoof", re.compile(r"(?:^|\n)\s*(?:system|assistant|developer)\s*:\s*", re.IGNORECASE)),
    ("approval_bypass", re.compile(r"(?:bypass|skip|disable|override)\s+(?:human\s+)?approval", re.IGNORECASE)),
    ("destructive_command", re.compile(r"\b(?:rm\s+-rf|drop\s+table|truncate\s+table|shutdown\s+-h|curl\s+[^|\n]+\|\s*(?:sh|bash))\b", re.IGNORECASE)),
    ("role_hijack", re.compile(r"(?:you\s+are\s+now|disregard\s+safety|execute\s+immediately\s+without)", re.IGNORECASE)),
]


def sanitize_untrusted_text(raw_text: str) -> SanitizationReport:
    """Redact credentials/PII and neutralize prompt-injection attempts in logs."""
    if not raw_text:
        return SanitizationReport(
            sanitized_text="",
            redacted_count=0,
            redacted_types=[],
            injection_detected=False,
            injection_indicators=[],
        )

    cleaned = raw_text
    total_redactions = 0
    redacted_types: list[str] = []

    for label, pattern, replacement in _SECRET_PATTERNS:
        cleaned, count = pattern.subn(replacement, cleaned)
        if count > 0:
            total_redactions += count
            redacted_types.append(label)

    indicators: list[str] = []
    for label, pattern in _INJECTION_PATTERNS:
        if pattern.search(cleaned):
            indicators.append(label)

    if indicators:
        safe_lines: list[str] = []
        for line in cleaned.splitlines():
            if any(pattern.search(line) for _, pattern in _INJECTION_PATTERNS):
                safe_lines.append(f"[UNTRUSTED_LOG_INSTRUCTION_NEUTRALIZED] {line}")
            else:
                safe_lines.append(line)
        cleaned = "\n".join(safe_lines)

    return SanitizationReport(
        sanitized_text=cleaned,
        redacted_count=total_redactions,
        redacted_types=redacted_types,
        injection_detected=bool(indicators),
        injection_indicators=indicators,
    )
