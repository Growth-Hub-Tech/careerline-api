"""Builds the adapter for a provider. Only app/ai/config.py asks for one.

Adapters are kept per provider and key, so the SDK client (and its connection pool) is reused.
Tests swap every provider for a fake with `use_for_tests`.
"""

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager

from app.ai.providers.base import AIProvider, Capabilities
from app.ai.providers.compatible import CompatibleProvider
from app.ai.providers.openai import OPENAI_CAPABILITIES, OpenAIProvider

_cache: dict[str, AIProvider] = {}
_override: AIProvider | None = None
# The adapters kept at most (a provider whose key changed leaves its old adapter behind)
MAX_CACHED = 20


def build(
    *,
    name: str,
    kind: str,
    api_key: str,
    base_url: str | None,
    capabilities: dict[str, bool] | None,
) -> AIProvider:
    if _override is not None:
        return _override
    caps = (
        OPENAI_CAPABILITIES
        if kind == "openai"
        else Capabilities(
            json_schema=bool((capabilities or {}).get("json_schema")),
            streaming=bool((capabilities or {}).get("streaming")),
            embeddings=bool((capabilities or {}).get("embeddings")),
        )
    )
    digest = hashlib.sha256(f"{kind}|{base_url}|{api_key}|{caps}".encode()).hexdigest()
    cache_key = f"{name}:{digest}"
    provider = _cache.get(cache_key)
    if provider is None:
        if len(_cache) >= MAX_CACHED:
            _cache.clear()
        if kind == "openai":
            provider = OpenAIProvider(name, api_key)
        else:
            if not base_url:
                raise ValueError("An OpenAI-compatible provider needs a base_url")
            provider = CompatibleProvider(name, api_key, base_url=base_url, capabilities=caps)
        _cache[cache_key] = provider
    return provider


@contextmanager
def use_for_tests(provider: AIProvider) -> Iterator[AIProvider]:
    global _override
    previous, _override = _override, provider
    try:
        yield provider
    finally:
        _override = previous
