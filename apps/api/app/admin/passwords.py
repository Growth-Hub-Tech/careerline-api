"""What makes an admin password acceptable. Admins can change every organisation's data, so the
rule is stricter than for learners."""

ADMIN_PASSWORD_MIN_LENGTH = 12

# Passwords that appear in docs, examples and first guesses
_KNOWN_DEFAULTS = {
    "admin",
    "administrator",
    "careerline",
    "changeme",
    "letmein",
    "password",
    "qwerty",
    "superadmin",
    "welcome",
}


def password_problem(password: str, email: str) -> str | None:
    """Why the password is refused, or None when it is acceptable."""
    if len(password) < ADMIN_PASSWORD_MIN_LENGTH:
        return f"Use at least {ADMIN_PASSWORD_MIN_LENGTH} characters"
    folded = password.casefold()
    stripped = folded.rstrip("0123456789!@#$%^&*.?")
    if folded in _KNOWN_DEFAULTS or stripped in _KNOWN_DEFAULTS or len(set(folded)) < 4:
        return "Choose a password that is harder to guess"
    if email.casefold().split("@")[0] in folded:
        return "Don't use your email address in the password"
    return None
