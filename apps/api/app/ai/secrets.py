"""Provider API keys at rest: encrypted with AI_SECRETS_KEY (Fernet), never sent to a browser.

AI_SECRETS_KEY may list several keys, comma-separated: the first encrypts, any of them decrypts,
so a key can be rotated by putting the new one first and re-saving the providers.
"""

from cryptography.fernet import Fernet, InvalidToken, MultiFernet

from app.ai.errors import AIConfigError
from app.core.config import settings


def _keyring() -> MultiFernet | None:
    raw = [k.strip() for k in settings.AI_SECRETS_KEY.split(",") if k.strip()]
    if not raw:
        return None
    return MultiFernet([Fernet(k) for k in raw])


def can_encrypt() -> bool:
    return _keyring() is not None


def encrypt(api_key: str) -> str:
    keyring = _keyring()
    if keyring is None:
        raise AIConfigError(
            "AI_SECRETS_KEY is not set on this server, so provider keys cannot be saved"
        )
    return keyring.encrypt(api_key.encode()).decode()


def decrypt(token: str) -> str | None:
    """The key, or None when it cannot be read (no AI_SECRETS_KEY, or a key that was rotated
    away): the provider then counts as not set up."""
    keyring = _keyring()
    if keyring is None:
        return None
    try:
        return keyring.decrypt(token.encode()).decode()
    except InvalidToken:
        return None


def last4(api_key: str) -> str:
    return api_key.strip()[-4:]
