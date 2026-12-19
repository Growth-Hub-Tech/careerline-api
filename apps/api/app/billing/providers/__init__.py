"""Payment providers. Only app/billing calls them (tests/test_architecture.py)."""

from app.billing.providers.base import PaymentProvider
from app.billing.providers.paystack import PaystackProvider

PROVIDERS: dict[str, PaymentProvider] = {"paystack": PaystackProvider()}
ACTIVE = "paystack"


def get_provider(name: str = ACTIVE) -> PaymentProvider:
    """The provider new payments use (or the one an older payment was made with)."""
    return PROVIDERS[name]
