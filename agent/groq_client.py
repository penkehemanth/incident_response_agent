"""Resilient Groq Async API wrapper with JSON recovery, retries, and model fallback."""

from dataclasses import dataclass
import json
import re
from typing import Any

from groq import (
    APIConnectionError,
    APIError,
    APITimeoutError,
    AsyncGroq,
    AuthenticationError,
    BadRequestError,
    RateLimitError,
)

from backend.config import Settings, get_settings


@dataclass
class GroqCompletionResult:
    """Structured result from Groq inference or failure info for fallback."""

    ok: bool
    data: dict[str, Any] | None = None
    model_used: str = ""
    error: str | None = None


def extract_and_repair_json(raw_text: str) -> dict[str, Any]:
    """Strip reasoning tags/markdown fences and parse JSON cleanly."""
    cleaned = (raw_text or "").strip()
    if not cleaned:
        raise ValueError("Empty LLM response")

    # Strip <think>...</think> emitted by reasoning models like qwen3-32b
    cleaned = re.sub(r"<think>.*?</think>", "", cleaned, flags=re.DOTALL | re.IGNORECASE).strip()

    # Strip ```json ... ``` fences
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", cleaned, flags=re.DOTALL | re.IGNORECASE)
    if fence_match:
        cleaned = fence_match.group(1).strip()

    try:
        parsed = json.loads(cleaned)
        if isinstance(parsed, dict):
            return parsed
    except json.JSONDecodeError:
        pass

    # Outermost braces extraction
    first_brace = cleaned.find("{")
    last_brace = cleaned.rfind("}")
    if first_brace != -1 and last_brace > first_brace:
        candidate = cleaned[first_brace : last_brace + 1]
        # Remove trailing commas before } or ]
        candidate = re.sub(r",\s*([}\]])", r"\1", candidate)
        parsed = json.loads(candidate)
        if isinstance(parsed, dict):
            return parsed

    raise ValueError("Unable to extract valid JSON object from model output")


async def generate_structured_json(
    *,
    system_prompt: str,
    user_prompt: str,
    settings: Settings | None = None,
    client_override: Any | None = None,
) -> GroqCompletionResult:
    """Call Groq with primary/fallback models, JSON mode recovery, and error handling."""
    cfg = settings or get_settings()
    if client_override is None and not cfg.groq_api_key.strip():
        return GroqCompletionResult(
            ok=False,
            error="GROQ_API_KEY is not configured in .env; deterministic fallback used.",
        )

    models_to_try = list(
        dict.fromkeys(
            m.strip()
            for m in [cfg.groq_model, cfg.groq_fallback_model, "llama-3.3-70b-versatile"]
            if m and m.strip()
        )
    )

    client = client_override or AsyncGroq(
        api_key=cfg.groq_api_key.strip(),
        timeout=cfg.groq_timeout_seconds,
        max_retries=1,
    )

    last_error = "Unknown Groq error"
    try:
        for model_name in models_to_try:
            for use_json_mode in (True, False):
                try:
                    kwargs: dict[str, Any] = {
                        "model": model_name,
                        "messages": [
                            {"role": "system", "content": system_prompt},
                            {"role": "user", "content": user_prompt},
                        ],
                        "temperature": 0.15,
                        "max_tokens": 2400,
                    }
                    if use_json_mode:
                        kwargs["response_format"] = {"type": "json_object"}

                    response = await client.chat.completions.create(**kwargs)
                    content = response.choices[0].message.content or ""
                    parsed = extract_and_repair_json(content)
                    return GroqCompletionResult(ok=True, data=parsed, model_used=model_name)

                except AuthenticationError as exc:
                    return GroqCompletionResult(
                        ok=False,
                        model_used=model_name,
                        error=f"Groq authentication failed: {exc}",
                    )
                except BadRequestError as exc:
                    # Explicitly handles Groq function-calling / json_object / parameter errors
                    err_text = str(exc)
                    last_error = f"Groq BadRequestError on {model_name} (json_mode={use_json_mode}): {err_text}"
                    if use_json_mode:
                        continue  # retry without response_format=json_object
                    break  # move to fallback model
                except (APITimeoutError, APIConnectionError, RateLimitError, APIError, TimeoutError, OSError) as exc:
                    last_error = f"Groq {type(exc).__name__} on {model_name}: {exc}"
                    break  # try next fallback model
                except (ValueError, json.JSONDecodeError, IndexError, AttributeError) as exc:
                    last_error = f"Malformed JSON from {model_name} (json_mode={use_json_mode}): {exc}"
                    if use_json_mode:
                        continue
                    break
                except Exception as exc:
                    last_error = f"Unexpected Groq client error on {model_name}: {type(exc).__name__}: {exc}"
                    break
    finally:
        if client_override is None:
            close_fn = getattr(client, "close", None)
            if callable(close_fn):
                try:
                    await close_fn()
                except Exception:
                    pass

    return GroqCompletionResult(ok=False, error=last_error)
