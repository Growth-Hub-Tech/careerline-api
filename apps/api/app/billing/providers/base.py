"""What billing needs from a payment provider. Business code (app/billing) only uses this
interface, so another provider is one more module here, never a rewrite of payments, credits or
subscriptions.
"""

from dataclasses import dataclass
from typing import Any, Protocol


class ProviderError(Exception):
    """The provider failed or did not answer: the caller answers 503 and nothing is charged."""


@dataclass(frozen=True)
class Initialized:
    authorization_url: str
    access_code: str


@dataclass(frozen=True)
class Transaction:
    """What the provider says about a payment. status: success, failed, abandoned, ongoing,
    pending, processing, queued or reversed."""

    status: str
    amount: int
    currency: str
    transaction_id: int | None
    channel: str | None
    # a reusable card authorization: what subscription renewals are charged to
    authorization_code: str | None = None
    # why it failed, in the provider's words (failed payments only)
    gateway_response: str | None = None


@dataclass(frozen=True)
class RefundStarted:
    provider_reference: str
    status: str


@dataclass(frozen=True)
class ProviderEvent:
    """A webhook, checked and read. kind: charge_success, charge_failed, refund_processed,
    refund_failed or other. event_id identifies it, so a retried event is recognised."""

    name: str
    kind: str
    event_id: str
    reference: str | None
    transaction: Transaction | None
    payload: dict[str, Any]


class PaymentProvider(Protocol):
    NAME: str

    def configured(self) -> bool: ...

    def new_reference(self) -> str: ...

    def valid_signature(self, body: bytes, signature: str | None) -> bool: ...

    def parse_event(self, body: bytes) -> ProviderEvent: ...

    async def initialize(
        self,
        *,
        email: str,
        amount: int,
        currency: str,
        reference: str,
        callback_url: str,
        metadata: dict[str, Any],
    ) -> Initialized: ...

    async def charge_authorization(
        self,
        *,
        email: str,
        amount: int,
        currency: str,
        reference: str,
        authorization_code: str,
        metadata: dict[str, Any],
    ) -> Transaction: ...

    async def verify(self, reference: str) -> Transaction: ...

    async def refund(self, reference: str, amount: int) -> RefundStarted: ...
