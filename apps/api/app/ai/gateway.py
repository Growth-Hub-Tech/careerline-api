"""The one way into an LLM. Business code calls run_task (or embed, stream_task) and never sees
a provider, a key or a model.

For every call the gateway:
1. checks the input against the task's input schema;
2. picks the model from the admin's settings (app/ai/config.py; the key is OPENAI_API_KEY);
3. checks the spending limits (app/ai/guard.py), so a call over a hard limit is never made;
4. calls the provider in a thread, retrying failures that may pass (timeouts, rate limits,
   provider errors) with backoff, then the fallback model, all within one deadline;
5. checks the answer against the task's output schema and its own check; an answer that fails
   is never returned;
6. records one ai_usage row whatever happened, with tokens, estimated cost and latency, and
   raises the budget alerts the call passed.

Failures reach the caller as AIUnavailableError (503), AIBudgetExceededError (402) or
AIOutputRejectedError (502), never as a provider's own exception.
"""

import asyncio
import json
import random
import time
import uuid
from collections.abc import AsyncIterator
from dataclasses import dataclass
from decimal import Decimal
from typing import Any

from pydantic import BaseModel, ValidationError

from app.ai import config, cost, guard, tokens, usage
from app.ai.context import AIContext
from app.ai.errors import (
    AIBudgetExceededError,
    AICreditsRequiredError,
    AIOutputRejectedError,
    AIUnavailableError,
    ProviderError,
)
from app.ai.providers.base import ChatRequest, ChatResponse
from app.ai.tasks import registry
from app.billing import catalogue, entitlements
from app.billing.credits import InsufficientCreditsError
from app.core.logging import get_logger
from app.db.session import AsyncSessionLocal

logger = get_logger(__name__)

# One call, retries and fallback included, ends within this. Under the job runner's handler
# timeout (240 s, app/jobs/runner.py), so a job is never killed mid-call.
TASK_DEADLINE_SECONDS = 200.0
# Tries per model before moving to the fallback
TRIES_PER_TARGET = 3
BACKOFF_SECONDS = (1.0, 3.0)
EMBED_TIMEOUT_SECONDS = 30.0
EMBEDDING_TASK = "embedding"

UNREADABLE = "The AI service gave an answer we could not read. Try again."
NO_ANSWER = "The AI service did not answer. Try again shortly."


@dataclass(frozen=True)
class TaskResult:
    output: Any
    provider: str
    model: str
    prompt_version: str
    usage_id: int | None


def _parse_json(text: str) -> dict[str, Any] | None:
    try:
        data = json.loads(text)
    except ValueError:
        return None
    return data if isinstance(data, dict) else None


async def _record(*, charged: bool, ctx: AIContext, task_key: str, **fields: Any) -> int | None:
    """Writes the usage row in its own transaction, and the alerts it raises when the call was
    charged for. A failure to write is logged and does not undo the call."""
    try:
        async with AsyncSessionLocal() as db:
            row = await usage.record(db, ctx=ctx, task_key=task_key, **fields)
            if charged:
                await guard.raise_alerts(db, ctx, task_key)
            await db.commit()
            return row.id
    except Exception:
        logger.exception("ai_usage_not_recorded", task=task_key)
        return None


async def is_available(task_key: str) -> bool:
    """Whether OPENAI_API_KEY is set and the task is on (budgets aside)."""
    try:
        async with AsyncSessionLocal() as db:
            await config.resolve(db, task_key)
    except AIUnavailableError:
        return False
    return True


async def _prepare(
    task_key: str,
    ctx: AIContext,
    prompt_version: str | None,
    est_text: tuple[str, ...],
    max_tokens: int,
) -> config.Route:
    """Resolves the route and checks the budgets; records and raises a refusal."""
    async with AsyncSessionLocal() as db:
        try:
            route = await config.resolve(db, task_key)
        except AIUnavailableError:
            await _record(
                charged=False,
                ctx=ctx,
                task_key=task_key,
                status="unavailable",
                prompt_version=prompt_version,
                error_code="not_configured",
            )
            raise
        est_tokens = tokens.estimate(*est_text) + max_tokens
        primary = route.primary
        est_cost = await cost.estimate(db, primary.model, est_tokens - max_tokens, max_tokens)
        try:
            await guard.check(db, ctx, task_key, est_tokens, est_cost)
        except AIBudgetExceededError:
            await _record(
                charged=False,
                ctx=ctx,
                task_key=task_key,
                status="refused_budget",
                prompt_version=prompt_version,
                provider=primary.provider_name,
                model=primary.model,
                error_code="budget",
            )
            raise
    return route


async def _cost(target: config.Target, input_tokens: int, output_tokens: int) -> Decimal | None:
    async with AsyncSessionLocal() as db:
        return await cost.estimate(db, target.model, input_tokens, output_tokens)


async def _call_with_retries(
    route: config.Route, build: Any, deadline: float
) -> tuple[ChatResponse, config.Target, int, bool]:
    """(response, target that answered, retries, fallback used). Raises the last ProviderError."""
    targets = [route.primary] + ([route.fallback] if route.fallback else [])
    retries = 0
    last: ProviderError = ProviderError("timeout", "No time left")
    for index, target in enumerate(targets):
        for attempt in range(TRIES_PER_TARGET):
            remaining = deadline - time.monotonic()
            if remaining < 1:
                raise last
            try:
                request: ChatRequest = build(target, remaining)
                response = await asyncio.to_thread(target.provider.chat, request)
                return response, target, retries, index > 0
            except ProviderError as error:
                last = error
                logger.warning(
                    "ai_provider_error",
                    provider=target.provider_name,
                    model=target.model,
                    kind=error.kind,
                    attempt=attempt + 1,
                )
                if not error.retryable or attempt == TRIES_PER_TARGET - 1:
                    break
                retries += 1
                pause = BACKOFF_SECONDS[min(attempt, len(BACKOFF_SECONDS) - 1)]
                await asyncio.sleep(min(pause * (0.5 + random.random()), max(0.0, remaining - 1)))
    raise last


async def _charge(task_key: str, ctx: AIContext) -> str | None:
    """An organisation's task takes its catalogue price in AI credits first (in its own
    transaction); the key to give it back with, or None when it is free."""
    if ctx.organisation_id is None:
        return None
    key = f"ai:{uuid.uuid4()}"
    async with AsyncSessionLocal() as db:
        try:
            charged = await entitlements.consume(
                db, ctx.organisation_id, catalogue.ai_usage_key(task_key), key
            )
        except InsufficientCreditsError as error:
            raise AICreditsRequiredError(str(error)) from error
        await db.commit()
    return key if charged else None


async def _refund(task_key: str, ctx: AIContext, key: str) -> None:
    assert ctx.organisation_id is not None
    async with AsyncSessionLocal() as db:
        await entitlements.release(db, ctx.organisation_id, catalogue.ai_usage_key(task_key), key)
        await db.commit()


async def run_task(
    task_key: str,
    inputs: BaseModel | dict[str, Any],
    ctx: AIContext | None = None,
    *,
    deadline: float | None = None,
) -> TaskResult:
    """Runs one task and returns its checked output. deadline: a time.monotonic() moment the
    call must end by (a job that makes several calls passes its own); at most
    TASK_DEADLINE_SECONDS from now. An organisation's task is paid in AI credits, and given
    back when it gives no usable answer."""
    ctx = ctx or AIContext()
    charge = await _charge(task_key, ctx)
    try:
        return await _run_task(task_key, inputs, ctx, deadline)
    except BaseException:
        if charge is not None:
            await _refund(task_key, ctx, charge)
        raise


async def _run_task(
    task_key: str,
    inputs: BaseModel | dict[str, Any],
    ctx: AIContext,
    deadline: float | None,
) -> TaskResult:
    task = registry.get(task_key)
    data = (
        inputs if isinstance(inputs, task.input_model) else task.input_model.model_validate(inputs)
    )
    prompt = task.render(data)
    default_max = task.max_tokens(data)
    started = time.monotonic()
    end = started + TASK_DEADLINE_SECONDS
    end = min(end, deadline) if deadline is not None else end

    route = await _prepare(task_key, ctx, task.version, (task.system, prompt), default_max)
    max_tokens = route.max_output_tokens or default_max
    temperature = route.temperature if route.temperature is not None else task.temperature
    schema = task.json_schema()

    def build(target: config.Target, remaining: float) -> ChatRequest:
        return ChatRequest(
            model=target.model,
            system=task.system,
            prompt=prompt,
            max_tokens=max_tokens,
            temperature=temperature,
            timeout=min(task.timeout, remaining),
            json=True,
            schema=schema,
            schema_name=task_key,
        )

    base = {"prompt_version": task.version}
    try:
        response, target, retries, fallback = await _call_with_retries(route, build, end)
    except ProviderError as error:
        await _record(
            charged=False,
            ctx=ctx,
            task_key=task_key,
            status="timeout" if error.kind == "timeout" else "failed",
            provider=route.primary.provider_name,
            model=route.primary.model,
            error_code=error.kind,
            latency_ms=int((time.monotonic() - started) * 1000),
            **base,
        )
        raise AIUnavailableError(NO_ANSWER) from error

    who = {
        "provider": target.provider_name,
        "model": target.model,
        "input_tokens": response.input_tokens,
        "output_tokens": response.output_tokens,
        "retries": retries,
        "fallback_used": fallback,
        "cost_usd": await _cost(target, response.input_tokens, response.output_tokens),
        "latency_ms": int((time.monotonic() - started) * 1000),
    }
    raw = _parse_json(response.text)
    try:
        if raw is None:
            raise ValueError("not a JSON object")
        output = task.parse(raw, data) if task.parse else task.output_model.model_validate(raw)
        if task.post_validate is not None:
            output = task.post_validate(output, data)
    except AIOutputRejectedError:
        await _record(
            charged=True,
            ctx=ctx,
            task_key=task_key,
            status="rejected",
            error_code="output_rejected",
            **who,
            **base,
        )
        raise
    except (ValueError, ValidationError) as error:
        logger.warning("ai_task_bad_output", task=task_key, error=type(error).__name__)
        await _record(
            charged=True,
            ctx=ctx,
            task_key=task_key,
            status="rejected",
            error_code="bad_output",
            **who,
            **base,
        )
        raise AIUnavailableError(UNREADABLE) from error

    usage_id = await _record(charged=True, ctx=ctx, task_key=task_key, status="ok", **who, **base)
    logger.info(
        "ai_task_done",
        task=task_key,
        model=target.model,
        provider=target.provider_name,
        seconds=round(time.monotonic() - started, 2),
        input_tokens=response.input_tokens,
        output_tokens=response.output_tokens,
        retries=retries,
        fallback=fallback,
    )
    return TaskResult(output, target.provider_name, target.model, task.version, usage_id)


async def stream_task(
    task_key: str, inputs: BaseModel | dict[str, Any], ctx: AIContext | None = None
) -> AsyncIterator[str]:
    """Streams a task's answer as text, for a screen that shows it as it is written. The
    stream is not checked as it goes: a caller that keeps the answer must check the whole text
    (run_task does that for JSON tasks). Usage is recorded when the stream ends."""
    ctx = ctx or AIContext()
    task = registry.get(task_key)
    data = (
        inputs if isinstance(inputs, task.input_model) else task.input_model.model_validate(inputs)
    )
    prompt = task.render(data)
    max_tokens = task.max_tokens(data)
    started = time.monotonic()
    route = await _prepare(task_key, ctx, task.version, (task.system, prompt), max_tokens)
    target = route.primary
    if not target.provider.capabilities.streaming:
        raise AIUnavailableError("The AI provider set up for this feature cannot stream")
    request = ChatRequest(
        model=target.model,
        system=task.system,
        prompt=prompt,
        max_tokens=route.max_output_tokens or max_tokens,
        temperature=route.temperature if route.temperature is not None else task.temperature,
        timeout=min(task.timeout, TASK_DEADLINE_SECONDS),
        json=False,
    )
    chunks = target.provider.stream(request)
    input_tokens = output_tokens = 0
    status, error_code = "ok", None
    try:
        while True:
            chunk = await asyncio.to_thread(next, chunks, None)
            if chunk is None:
                break
            input_tokens = chunk.input_tokens or input_tokens
            output_tokens = chunk.output_tokens or output_tokens
            if chunk.text:
                yield chunk.text
    except ProviderError as error:
        status, error_code = ("timeout" if error.kind == "timeout" else "failed"), error.kind
        raise AIUnavailableError(NO_ANSWER) from error
    finally:
        await _record(
            charged=True,
            ctx=ctx,
            task_key=task_key,
            status=status,
            error_code=error_code,
            prompt_version=task.version,
            provider=target.provider_name,
            model=target.model,
            input_tokens=input_tokens,
            output_tokens=output_tokens,
            cost_usd=await _cost(target, input_tokens, output_tokens),
            latency_ms=int((time.monotonic() - started) * 1000),
        )


async def embed(texts: list[str], ctx: AIContext | None = None) -> list[list[float]]:
    """One vector per text, from the embedding model in the admin's settings."""
    return (await embed_with_model(texts, ctx))[1]


async def embed_with_model(
    texts: list[str], ctx: AIContext | None = None
) -> tuple[str, list[list[float]]]:
    """(the embedding model used, one vector per text): keep the model with stored vectors,
    so vectors of different models are never compared."""
    ctx = ctx or AIContext()
    if not texts:
        return "", []
    started = time.monotonic()
    async with AsyncSessionLocal() as db:
        try:
            target = await config.resolve_embeddings(db)
        except AIUnavailableError:
            await _record(
                charged=False,
                ctx=ctx,
                task_key=EMBEDDING_TASK,
                status="unavailable",
                error_code="not_configured",
            )
            raise
        est_tokens = tokens.estimate(*texts)
        est_cost = await cost.estimate(db, target.model, est_tokens, 0)
        try:
            await guard.check(db, ctx, EMBEDDING_TASK, est_tokens, est_cost)
        except AIBudgetExceededError:
            await _record(
                charged=False,
                ctx=ctx,
                task_key=EMBEDDING_TASK,
                status="refused_budget",
                provider=target.provider_name,
                model=target.model,
                error_code="budget",
            )
            raise
    who = {
        "provider": target.provider_name,
        "model": target.model,
    }
    try:
        response = await asyncio.to_thread(
            target.provider.embed, target.model, texts, EMBED_TIMEOUT_SECONDS
        )
    except ProviderError as error:
        await _record(
            charged=False,
            ctx=ctx,
            task_key=EMBEDDING_TASK,
            status="timeout" if error.kind == "timeout" else "failed",
            error_code=error.kind,
            latency_ms=int((time.monotonic() - started) * 1000),
            **who,
        )
        raise AIUnavailableError(NO_ANSWER) from error
    if len(response.vectors) != len(texts):
        await _record(
            charged=True,
            ctx=ctx,
            task_key=EMBEDDING_TASK,
            status="rejected",
            error_code="bad_output",
            input_tokens=response.input_tokens,
            **who,
        )
        raise AIUnavailableError(UNREADABLE)
    await _record(
        charged=True,
        ctx=ctx,
        task_key=EMBEDDING_TASK,
        status="ok",
        input_tokens=response.input_tokens,
        cost_usd=await _cost(target, response.input_tokens, 0),
        latency_ms=int((time.monotonic() - started) * 1000),
        **who,
    )
    return target.model, response.vectors
