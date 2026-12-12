"""The OpenAI adapter, and the only module that imports the OpenAI SDK. The same adapter serves
OpenAI-compatible providers (another base_url): see compatible.py.

The SDK's own retries are off (max_retries=0): app/ai/gateway retries, within one deadline.
"""

from collections.abc import Iterator
from typing import Any

import openai as sdk

from app.ai.errors import ProviderError
from app.ai.providers.base import (
    Capabilities,
    ChatRequest,
    ChatResponse,
    EmbedResponse,
    ProviderBalance,
    StreamChunk,
)

OPENAI_CAPABILITIES = Capabilities(json_schema=True, streaming=True, embeddings=True)


def _normalise(error: Exception) -> ProviderError:
    if isinstance(error, sdk.APITimeoutError):
        return ProviderError("timeout", "The provider took too long")
    if isinstance(error, sdk.APIConnectionError):
        return ProviderError("connection", "Could not reach the provider")
    if isinstance(error, sdk.RateLimitError):
        return ProviderError("rate_limited", "The provider is limiting requests")
    if isinstance(error, sdk.AuthenticationError | sdk.PermissionDeniedError):
        return ProviderError("auth", "The provider refused the API key")
    if isinstance(error, sdk.NotFoundError):
        return ProviderError("not_found", "The provider does not have this model")
    if isinstance(error, sdk.InternalServerError):
        return ProviderError("server", "The provider had an error")
    if isinstance(error, sdk.APIStatusError):
        if error.status_code >= 500:
            return ProviderError("server", "The provider had an error")
        return ProviderError(
            "bad_request", f"The provider refused the request ({error.status_code})"
        )
    return ProviderError("server", type(error).__name__)


class OpenAIProvider:
    kind = "openai"

    def __init__(
        self,
        name: str,
        api_key: str,
        *,
        base_url: str | None = None,
        capabilities: Capabilities = OPENAI_CAPABILITIES,
    ):
        self.name = name
        self.capabilities = capabilities
        self._client = sdk.OpenAI(api_key=api_key, base_url=base_url, max_retries=0)

    def _response_format(self, request: ChatRequest) -> dict[str, Any] | None:
        if not request.json:
            return None
        if request.schema is not None and self.capabilities.json_schema:
            # strict=False: the schema guides the model; the gateway still checks the answer
            return {
                "type": "json_schema",
                "json_schema": {
                    "name": request.schema_name,
                    "schema": request.schema,
                    "strict": False,
                },
            }
        return {"type": "json_object"}

    def _kwargs(self, request: ChatRequest) -> dict[str, Any]:
        kwargs: dict[str, Any] = {
            "model": request.model,
            "messages": [
                {"role": "system", "content": request.system},
                {"role": "user", "content": request.prompt},
            ],
            "max_tokens": request.max_tokens,
        }
        if request.temperature is not None:
            kwargs["temperature"] = request.temperature
        response_format = self._response_format(request)
        if response_format is not None:
            kwargs["response_format"] = response_format
        return kwargs

    def chat(self, request: ChatRequest) -> ChatResponse:
        try:
            response = self._client.with_options(timeout=request.timeout).chat.completions.create(
                **self._kwargs(request)
            )
        except sdk.OpenAIError as error:
            raise _normalise(error) from error
        usage = getattr(response, "usage", None)
        return ChatResponse(
            text=(response.choices[0].message.content or "") if response.choices else "",
            input_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
            output_tokens=int(getattr(usage, "completion_tokens", 0) or 0),
        )

    def stream(self, request: ChatRequest) -> Iterator[StreamChunk]:
        try:
            events = self._client.with_options(timeout=request.timeout).chat.completions.create(
                **self._kwargs(request), stream=True, stream_options={"include_usage": True}
            )
            for event in events:
                usage = getattr(event, "usage", None)
                text = ""
                if event.choices:
                    text = event.choices[0].delta.content or ""
                yield StreamChunk(
                    text=text,
                    input_tokens=getattr(usage, "prompt_tokens", None) if usage else None,
                    output_tokens=getattr(usage, "completion_tokens", None) if usage else None,
                )
        except sdk.OpenAIError as error:
            raise _normalise(error) from error

    def embed(self, model: str, texts: list[str], timeout: float) -> EmbedResponse:
        try:
            response = self._client.with_options(timeout=timeout).embeddings.create(
                model=model, input=texts
            )
        except sdk.OpenAIError as error:
            raise _normalise(error) from error
        usage = getattr(response, "usage", None)
        return EmbedResponse(
            vectors=[list(item.embedding) for item in response.data],
            input_tokens=int(getattr(usage, "prompt_tokens", 0) or 0),
        )

    def validate_credentials(self, model: str) -> None:
        # One tiny real request: proves the key works and the model is available to it
        self.chat(
            ChatRequest(
                model=model,
                system="Answer with JSON only.",
                prompt='Answer {"ok": true}',
                max_tokens=10,
                temperature=None,
                timeout=20.0,
            )
        )

    def balance(self) -> ProviderBalance | None:
        # OpenAI's API does not expose an account's remaining credit to an API key
        return None
