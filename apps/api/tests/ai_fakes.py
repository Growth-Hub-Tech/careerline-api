"""A fake AI provider for tests: no test ever calls a real LLM.

    provider = install_fake_ai(monkeypatch, lambda request: '{"explanation": "..."}')

installs it in place of every provider (app/ai/providers/factory), sets a fake
OPENAI_API_KEY so the environment provider is "set up", and removes the gateway's backoff
pauses. The handler gets each ChatRequest and returns the answer text, or raises ProviderError.
"""

import hashlib
import json
import re
from collections.abc import Callable, Iterator

from app.ai import gateway
from app.ai.providers import factory
from app.ai.providers.base import (
    Capabilities,
    ChatRequest,
    ChatResponse,
    EmbedResponse,
    ProviderBalance,
    StreamChunk,
)
from app.core.config import settings

Handler = Callable[[ChatRequest], str]


def fake_vector(text: str) -> list[float]:
    """A stand-in embedding: the same text gives the same vector, different texts point in
    unrelated directions (like a real model on unrelated texts)."""
    digest = hashlib.sha256(text.encode()).digest()
    return [b / 127.5 - 1.0 for b in digest[:16]]


class FakeProvider:
    name = "fake"
    kind = "openai"

    def __init__(self, handler: Handler, *, tokens: tuple[int, int] = (100, 50)):
        self.handler = handler
        self.tokens = tokens
        self.capabilities = Capabilities(json_schema=True, streaming=True, embeddings=True)
        self.calls: list[ChatRequest] = []
        self.balance_figure: ProviderBalance | None = None
        self.validate_error: Exception | None = None

    def chat(self, request: ChatRequest) -> ChatResponse:
        self.calls.append(request)
        text = self.handler(request)
        return ChatResponse(text=text, input_tokens=self.tokens[0], output_tokens=self.tokens[1])

    def stream(self, request: ChatRequest) -> Iterator[StreamChunk]:
        self.calls.append(request)
        text = self.handler(request)
        for word in text.split(" "):
            yield StreamChunk(text=word + " ")
        yield StreamChunk(input_tokens=self.tokens[0], output_tokens=self.tokens[1])

    def embed(self, model: str, texts: list[str], timeout: float) -> EmbedResponse:
        return EmbedResponse(
            vectors=[fake_vector(t) for t in texts],
            input_tokens=sum(len(t) for t in texts),
        )

    def validate_credentials(self, model: str) -> None:
        if self.validate_error is not None:
            raise self.validate_error

    def balance(self) -> ProviderBalance | None:
        return self.balance_figure


def install_fake_ai(monkeypatch, handler: Handler, **kwargs) -> FakeProvider:
    provider = FakeProvider(handler, **kwargs)
    # monkeypatch puts everything back after the test
    monkeypatch.setattr(factory, "_override", provider)
    monkeypatch.setattr(settings, "OPENAI_API_KEY", "sk-test-not-a-real-key")
    monkeypatch.setattr(gateway, "BACKOFF_SECONDS", (0.0, 0.0))
    return provider


def _all_ok(request: ChatRequest) -> str:
    indexes = re.findall(r"^\[(\d+)\]", request.prompt, flags=re.MULTILINE)
    return json.dumps(
        {"verdicts": [{"index": int(i), "verdict": "ok", "reason": "Fine."} for i in indexes]}
    )


# What the question bank's helper tasks answer unless a test says otherwise
BANK_DEFAULTS: dict[str, Handler] = {
    "assessment_generation": lambda request: json.dumps(
        {
            "competencies": [
                {"name": "Core concepts", "learning_objective": "the candidate can apply them"}
            ]
        }
    ),
    "question_validation": _all_ok,
}


def by_task(**handlers: Handler) -> Handler:
    """A handler that answers each AI task with its own handler (by task key), falling back to
    BANK_DEFAULTS; any other task fails the test loudly."""

    def handle(request: ChatRequest) -> str:
        handler = handlers.get(request.schema_name) or BANK_DEFAULTS.get(request.schema_name)
        if handler is None:
            raise AssertionError(f"the test did not expect the AI task {request.schema_name}")
        return handler(request)

    return handle
