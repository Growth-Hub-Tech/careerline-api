"""Paystack, the payment provider (implements app/billing/providers/base.PaymentProvider):
start a transaction, check one, charge a saved card, refund, and read a signed webhook.

- The secret key is settings.PAYSTACK_SECRET_KEY, from the environment only. Without it nothing
  here is called (the payment routes answer 503 first).
- Every call has a timeout. Paystack failing or not answering is PaystackError; the caller turns
  it into a 503 and nothing is charged.
- Amounts are in the smallest unit (kobo), as Paystack wants them.
- Tests never reach Paystack: they set TRANSPORT to an httpx.MockTransport.
"""

import hashlib
import hmac
import json
import secrets
from typing import Any

import httpx

from app.billing.providers.base import (
    Initialized,
    ProviderError,
    ProviderEvent,
    RefundStarted,
    Transaction,
)
from app.core.config import settings
from app.core.logging import get_logger

logger = get_logger(__name__)

PAYSTACK_BASE_URL = "https://api.paystack.co"  # the same for test (sk_test_) and live keys
# A call that takes longer is given up: PaystackError, so the caller answers 503
PAYSTACK_TIMEOUT_SECONDS = 15.0

# None = the real network; tests replace it with httpx.MockTransport
TRANSPORT: httpx.AsyncBaseTransport | None = None

NAME = "paystack"
# Paystack's event names, as the provider-neutral kinds billing handles
EVENT_KINDS = {
    "charge.success": "charge_success",
    "charge.failed": "charge_failed",
    "refund.processed": "refund_processed",
    "refund.failed": "refund_failed",
}


class PaystackError(ProviderError):
    pass


class PaystackProvider:
    """Paystack behind the provider interface; the module's functions do the work."""

    NAME = NAME

    def configured(self) -> bool:
        return configured()

    def new_reference(self) -> str:
        return new_reference()

    def valid_signature(self, body: bytes, signature: str | None) -> bool:
        return valid_signature(body, signature, settings.PAYSTACK_SECRET_KEY)

    def parse_event(self, body: bytes) -> ProviderEvent:
        return parse_event(body)

    async def initialize(self, **kwargs: Any) -> Initialized:
        return await initialize(**kwargs)

    async def charge_authorization(self, **kwargs: Any) -> Transaction:
        return await charge_authorization(**kwargs)

    async def verify(self, reference: str) -> Transaction:
        return await verify(reference)

    async def refund(self, reference: str, amount: int) -> RefundStarted:
        return await refund(reference, amount)


def configured() -> bool:
    return bool(settings.PAYSTACK_SECRET_KEY)


def new_reference() -> str:
    return f"cl_{secrets.token_hex(12)}"


def valid_signature(body: bytes, signature: str | None, secret: str) -> bool:
    """Paystack signs each webhook: x-paystack-signature is the HMAC-SHA512 of the raw body
    with the secret key, in hex."""
    if not secret or not signature:
        return False
    expected = hmac.new(secret.encode(), body, hashlib.sha512).hexdigest()
    return hmac.compare_digest(expected, signature.strip().lower())


async def _call(method: str, path: str, json: dict[str, Any] | None = None) -> dict[str, Any]:
    if not configured():
        raise PaystackError("PAYSTACK_SECRET_KEY is not set")
    headers = {"Authorization": f"Bearer {settings.PAYSTACK_SECRET_KEY}"}
    try:
        async with httpx.AsyncClient(
            base_url=settings.PAYSTACK_BASE_URL or PAYSTACK_BASE_URL,
            timeout=PAYSTACK_TIMEOUT_SECONDS,
            transport=TRANSPORT,
        ) as client:
            response = await client.request(method, path, json=json, headers=headers)
    except httpx.HTTPError as exc:
        logger.warning("paystack_unreachable", path=path, error=type(exc).__name__)
        raise PaystackError("Paystack did not answer") from exc
    try:
        body = response.json()
    except ValueError:
        body = {}
    if response.status_code >= 400 or not body.get("status"):
        logger.warning(
            "paystack_refused", path=path, status=response.status_code, message=body.get("message")
        )
        raise PaystackError(f"Paystack answered {response.status_code}")
    data = body.get("data")
    if not isinstance(data, dict):
        raise PaystackError("Paystack's answer had no data")
    return data


async def initialize(
    *,
    email: str,
    amount: int,
    currency: str,
    reference: str,
    callback_url: str,
    metadata: dict[str, Any],
) -> Initialized:
    data = await _call(
        "POST",
        "/transaction/initialize",
        json={
            "email": email,
            "amount": amount,
            "currency": currency,
            "reference": reference,
            "callback_url": callback_url,
            "metadata": metadata,
        },
    )
    url, code = data.get("authorization_url"), data.get("access_code")
    if not isinstance(url, str) or not url.startswith("https://"):
        raise PaystackError("Paystack's answer had no authorization_url")
    return Initialized(authorization_url=url, access_code=str(code or ""))


async def charge_authorization(
    *,
    email: str,
    amount: int,
    currency: str,
    reference: str,
    authorization_code: str,
    metadata: dict[str, Any],
) -> Transaction:
    """Charge a saved card again (subscription renewals). Paystack refuses a reference it has
    seen, so the same reference can never be charged twice."""
    data = await _call(
        "POST",
        "/transaction/charge_authorization",
        json={
            "email": email,
            "amount": amount,
            "currency": currency,
            "reference": reference,
            "authorization_code": authorization_code,
            "metadata": metadata,
        },
    )
    return transaction_from(data)


async def verify(reference: str) -> Transaction:
    data = await _call("GET", f"/transaction/verify/{reference}")
    return transaction_from(data)


def transaction_from(data: dict[str, Any]) -> Transaction:
    raw_id = data.get("id")
    return Transaction(
        status=str(data.get("status") or ""),
        amount=int(data.get("amount") or 0),
        currency=str(data.get("currency") or ""),
        transaction_id=int(raw_id)
        if isinstance(raw_id, int | str) and str(raw_id).isdigit()
        else None,
        channel=data.get("channel") if isinstance(data.get("channel"), str) else None,
        authorization_code=_reusable_authorization(data.get("authorization")),
        gateway_response=str(data["gateway_response"])[:200]
        if isinstance(data.get("gateway_response"), str)
        else None,
    )


async def refund(reference: str, amount: int) -> RefundStarted:
    """Give a paid transaction's money back (whole). Paystack answers at once with a pending
    refund; refund.processed (or refund.failed) arrives by webhook."""
    data = await _call("POST", "/refund", json={"transaction": reference, "amount": amount})
    return RefundStarted(
        provider_reference=str(data.get("id") or ""), status=str(data.get("status") or "")
    )


def parse_event(body: bytes) -> ProviderEvent:
    """A webhook body (already signature-checked). ValueError when it is not a JSON object."""
    event = json.loads(body)
    if not isinstance(event, dict):
        raise ValueError("not a JSON object")
    name = str(event.get("event") or "")
    raw = event.get("data")
    data: dict[str, Any] = raw if isinstance(raw, dict) else {}
    kind = EVENT_KINDS.get(name, "other")
    # a refund event names the payment it gives back under data.transaction
    source = data
    if kind.startswith("refund_") and isinstance(data.get("transaction"), dict):
        source = data["transaction"]
    reference = next(
        (
            value
            for value in (source.get("reference"), data.get("transaction_reference"))
            if isinstance(value, str) and value
        ),
        None,
    )
    return ProviderEvent(
        name=name[:80],
        kind=kind,
        event_id=str(data.get("id") or hashlib.sha256(body).hexdigest())[:128],
        reference=reference[:64] if reference else None,
        transaction=transaction_from(data) if kind.startswith("charge_") else None,
        payload=event,
    )


def _reusable_authorization(value: Any) -> str | None:
    if not isinstance(value, dict) or value.get("reusable") is not True:
        return None
    code = value.get("authorization_code")
    return code[:64] if isinstance(code, str) and code.startswith("AUTH_") else None
