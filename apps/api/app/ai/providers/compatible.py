"""OpenAI-compatible providers: any service that speaks OpenAI's chat API at its own address.

They reuse the OpenAI adapter with another base_url. What each one supports (JSON schemas,
streaming, embeddings) differs, so the admin records it on the provider; by default only plain
JSON answers are asked for.
"""

from app.ai.providers.base import Capabilities
from app.ai.providers.openai import OpenAIProvider


class CompatibleProvider(OpenAIProvider):
    kind = "compatible"

    def __init__(self, name: str, api_key: str, *, base_url: str, capabilities: Capabilities):
        super().__init__(name, api_key, base_url=base_url, capabilities=capabilities)
