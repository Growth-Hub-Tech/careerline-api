"""Builds the adapter for the server's OpenAI key. Only app/ai/config.py asks for one.

The adapter is kept per key, so the SDK client (and its connection pool) is reused. Tests swap
the provider for a fake with `use_for_tests`.
"""

import hashlib
from collections.abc import Iterator
from contextlib import contextmanager

from app.ai.providers.base import AIProvider
from app.ai.providers.openai import OpenAIProvider

_cache: dict[str, AIProvider] = {}
_override: AIProvider | None = None


def build(*, name: str, api_key: str) -> AIProvider:
    if _override is not None:
        return _override
    cache_key = f"{name}:{hashlib.sha256(api_key.encode()).hexdigest()}"
    provider = _cache.get(cache_key)
    if provider is None:
        _cache.clear()  # a changed key leaves no old client behind
        provider = OpenAIProvider(name, api_key)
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
