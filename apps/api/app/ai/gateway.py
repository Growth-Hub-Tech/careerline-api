"""Every AI task goes through run_json_task: one place for the model, timeouts, logging and
checking that the answer is the JSON the caller asked for.

Without OPENAI_API_KEY, or when the provider fails or answers something that is not JSON, it
raises AIUnavailableError (503 ai_unavailable), so callers never get half an answer.
"""

import asyncio
import json
import time
from typing import Any

from app.ai.providers import openai as provider
from app.core.exceptions import ServiceUnavailableError
from app.core.logging import get_logger

logger = get_logger(__name__)

# The model for structured tasks (assessment questions, candidate summaries)
TASK_MODEL = "gpt-4o-mini"
# Generating a set of questions takes longer than the provider's default request timeout
TASK_TIMEOUT_SECONDS = 120.0


class AIUnavailableError(ServiceUnavailableError):
    code = "ai_unavailable"


def is_configured() -> bool:
    return provider.get_client() is not None


def _call(system: str, prompt: str, max_tokens: int, temperature: float) -> tuple[str, Any]:
    client = provider.get_client()
    if client is None:
        raise AIUnavailableError("AI is not set up on this server")
    response = client.with_options(timeout=TASK_TIMEOUT_SECONDS).chat.completions.create(
        model=TASK_MODEL,
        messages=[{"role": "system", "content": system}, {"role": "user", "content": prompt}],
        max_tokens=max_tokens,
        temperature=temperature,
        response_format={"type": "json_object"},
    )
    return response.choices[0].message.content or "", getattr(response, "usage", None)


async def run_json_task(
    task: str, system: str, prompt: str, *, max_tokens: int = 2000, temperature: float = 0.4
) -> dict[str, Any]:
    """Runs one task and returns its JSON object. The blocking SDK call runs in a thread."""
    started = time.monotonic()
    try:
        text, usage = await asyncio.to_thread(_call, system, prompt, max_tokens, temperature)
    except AIUnavailableError:
        raise
    except Exception as error:
        logger.warning("ai_task_failed", task=task, error=type(error).__name__)
        raise AIUnavailableError("The AI service did not answer. Try again shortly.") from error
    try:
        data = json.loads(text)
    except ValueError:
        data = None
    if not isinstance(data, dict):
        logger.warning("ai_task_bad_json", task=task)
        raise AIUnavailableError("The AI service gave an answer we could not read. Try again.")
    logger.info(
        "ai_task_done",
        task=task,
        model=TASK_MODEL,
        seconds=round(time.monotonic() - started, 2),
        prompt_tokens=getattr(usage, "prompt_tokens", None),
        completion_tokens=getattr(usage, "completion_tokens", None),
    )
    return data
