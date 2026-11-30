import json
import os
import time
from typing import Any, Callable, TypeVar
from uuid import UUID

import httpx
from pydantic import BaseModel, ValidationError
from sqlmodel import Session

from app.guardrails import check_guardrails_before_model_call
from app.models import UsageLedger

T = TypeVar("T", bound=BaseModel)

HttpPostFn = Callable[[str, dict[str, str], dict[str, Any], float], httpx.Response]


class AllModelsFailedError(RuntimeError):
    """Raised when every model in the fallback chain fails."""


def get_model_chain(task_type: str) -> list[str]:
    env_key = f"MODEL_CHAIN_{task_type.upper()}"
    raw = (
        os.getenv(env_key)
        or os.getenv("MODEL_CHAIN_DEFAULT")
        or os.getenv("OPENROUTER_FALLBACK_MODELS")
        or "openrouter/free"
    )
    models = [m.strip() for m in raw.split(",") if m.strip()]
    return models or ["openrouter/free"]


def _default_http_post(
    url: str,
    headers: dict[str, str],
    payload: dict[str, Any],
    timeout_seconds: float,
) -> httpx.Response:
    return httpx.post(url, headers=headers, json=payload, timeout=timeout_seconds)


def _friendly_error_for_status(status_code: int) -> str:
    if status_code == 429:
        return "AI model is temporarily rate-limited."
    if status_code in (401, 403):
        return "AI model authentication failed."
    if status_code >= 500:
        return "AI model provider is temporarily unavailable."
    return "AI model request could not be completed."


def _record_ledger(
    session: Session,
    workspace_id: UUID,
    task_type: str,
    model: str,
    usage: dict[str, Any],
    success: bool,
    friendly_error: str | None = None,
    run_id: UUID | None = None,
    agent_id: UUID | None = None,
) -> None:
    prompt_tokens = int(usage.get("prompt_tokens", 0) or 0)
    completion_tokens = int(usage.get("completion_tokens", 0) or 0)
    total_tokens = int(
        usage.get("total_tokens", prompt_tokens + completion_tokens) or 0
    )
    cost_usd = float(usage.get("cost", 0.0) or 0.0)
    row = UsageLedger(
        workspace_id=workspace_id,
        run_id=run_id,
        agent_id=agent_id,
        task_type=task_type,
        model=model,
        prompt_tokens=prompt_tokens,
        completion_tokens=completion_tokens,
        total_tokens=total_tokens,
        cost_usd=cost_usd,
        success=success,
        friendly_error=friendly_error,
    )
    session.add(row)
    session.commit()


def call_model_json(
    session: Session,
    workspace_id: UUID,
    task_type: str,
    prompt: str,
    output_model: type[T],
    run_id: UUID | None = None,
    agent_id: UUID | None = None,
    http_post_fn: HttpPostFn | None = None,
    sleep_fn: Callable[[float], None] = time.sleep,
    max_transient_retries: int = 2,
    timeout_seconds: float = 30.0,
) -> tuple[T, str, int, float]:
    """Call OpenRouter models in fallback order, validate strict JSON, and log usage."""
    check_guardrails_before_model_call(
        session=session,
        workspace_id=workspace_id,
        agent_id=agent_id,
    )
    api_key = os.getenv("OPENROUTER_API_KEY", "")
    base_url = os.getenv("OPENROUTER_BASE_URL", "https://openrouter.ai/api/v1").rstrip("/")
    post = http_post_fn or _default_http_post
    chain = get_model_chain(task_type)

    if not api_key and http_post_fn is None:
        raise AllModelsFailedError(
            "AI model key is not configured. Add OPENROUTER_API_KEY and retry."
        )

    headers = {
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }

    for model in chain:
        repair_attempted = False
        current_prompt = prompt

        for attempt in range(max_transient_retries + 1):
            payload = {
                "model": model,
                "messages": [
                    {
                        "role": "system",
                        "content": (
                            "Return ONLY valid JSON matching the requested schema. "
                            "Do not include markdown fences or extra text."
                        ),
                    },
                    {"role": "user", "content": current_prompt},
                ],
                "response_format": {"type": "json_object"},
            }
            try:
                resp = post(
                    f"{base_url}/chat/completions",
                    headers,
                    payload,
                    timeout_seconds,
                )
            except httpx.TimeoutException:
                _record_ledger(
                    session=session,
                    workspace_id=workspace_id,
                    task_type=task_type,
                    model=model,
                    usage={},
                    success=False,
                    friendly_error="AI model request timed out.",
                    run_id=run_id,
                    agent_id=agent_id,
                )
                if attempt < max_transient_retries:
                    sleep_fn(0.5 * (2**attempt))
                    continue
                break
            except httpx.HTTPError:
                _record_ledger(
                    session=session,
                    workspace_id=workspace_id,
                    task_type=task_type,
                    model=model,
                    usage={},
                    success=False,
                    friendly_error="Could not reach the AI model provider.",
                    run_id=run_id,
                    agent_id=agent_id,
                )
                break

            if resp.status_code in (429, 500, 502, 503, 504):
                _record_ledger(
                    session=session,
                    workspace_id=workspace_id,
                    task_type=task_type,
                    model=model,
                    usage={},
                    success=False,
                    friendly_error=_friendly_error_for_status(resp.status_code),
                    run_id=run_id,
                    agent_id=agent_id,
                )
                if attempt < max_transient_retries:
                    sleep_fn(0.5 * (2**attempt))
                    continue
                break

            if resp.status_code >= 400:
                _record_ledger(
                    session=session,
                    workspace_id=workspace_id,
                    task_type=task_type,
                    model=model,
                    usage={},
                    success=False,
                    friendly_error=_friendly_error_for_status(resp.status_code),
                    run_id=run_id,
                    agent_id=agent_id,
                )
                break

            body = resp.json()
            usage = body.get("usage") or {}
            content = (
                ((body.get("choices") or [{}])[0].get("message") or {}).get("content")
                or ""
            )

            try:
                parsed = output_model.model_validate_json(content)
                total_tokens = int(usage.get("total_tokens", 0) or 0)
                cost_usd = float(usage.get("cost", 0.0) or 0.0)
                _record_ledger(
                    session=session,
                    workspace_id=workspace_id,
                    task_type=task_type,
                    model=model,
                    usage=usage,
                    success=True,
                    run_id=run_id,
                    agent_id=agent_id,
                )
                return parsed, model, total_tokens, cost_usd
            except (ValidationError, json.JSONDecodeError, ValueError):
                _record_ledger(
                    session=session,
                    workspace_id=workspace_id,
                    task_type=task_type,
                    model=model,
                    usage=usage,
                    success=False,
                    friendly_error="AI model returned invalid JSON output.",
                    run_id=run_id,
                    agent_id=agent_id,
                )
                if not repair_attempted:
                    repair_attempted = True
                    current_prompt = (
                        f"Your previous output was not valid JSON for the schema.\n"
                        f"Schema: {json.dumps(output_model.model_json_schema())}\n"
                        f"Original request: {prompt}\n"
                        f"Return ONLY valid JSON."
                    )
                    continue
                break

    raise AllModelsFailedError(
        "All AI models are temporarily unavailable. The run is paused so you can retry."
    )
