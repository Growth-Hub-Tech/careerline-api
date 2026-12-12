"""What every provider adapter offers. Business code never sees this: it calls app/ai/gateway.

Adapters are synchronous (the gateway runs them in a thread) and raise only ProviderError.
"""

from collections.abc import Iterator
from dataclasses import dataclass, field
from typing import Any, Protocol


@dataclass(frozen=True)
class Capabilities:
    json_schema: bool = False  # answers constrained to a JSON schema
    streaming: bool = False
    embeddings: bool = False


@dataclass(frozen=True)
class ChatRequest:
    model: str
    system: str
    prompt: str
    max_tokens: int
    temperature: float | None
    timeout: float
    # When set, the answer must be a JSON object; with a schema too, constrained to it when the
    # provider supports that (it is checked again afterwards either way)
    json: bool = True
    schema: dict[str, Any] | None = None
    schema_name: str = "answer"


@dataclass
class ChatResponse:
    text: str
    input_tokens: int = 0
    output_tokens: int = 0


@dataclass
class StreamChunk:
    text: str = ""
    # Set on the last chunk when the provider reports it
    input_tokens: int | None = None
    output_tokens: int | None = None


@dataclass
class EmbedResponse:
    vectors: list[list[float]] = field(default_factory=list)
    input_tokens: int = 0


@dataclass(frozen=True)
class ProviderBalance:
    """Credit the provider itself reports. Only adapters whose API exposes it return one."""

    available_usd: float | None
    source: str


class AIProvider(Protocol):
    name: str
    kind: str
    capabilities: Capabilities

    def chat(self, request: ChatRequest) -> ChatResponse: ...

    def stream(self, request: ChatRequest) -> Iterator[StreamChunk]: ...

    def embed(self, model: str, texts: list[str], timeout: float) -> EmbedResponse: ...

    def validate_credentials(self, model: str) -> None:
        """Raises ProviderError when the key or the model cannot be used."""
        ...

    def balance(self) -> ProviderBalance | None: ...
