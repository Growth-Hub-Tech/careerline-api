"""The platform's own records: feature flags and the audit log.

The only package that writes `feature_flags` and `audit_logs` (tests/test_architecture.py).
Everything else calls these functions.
"""

from app.platform import audit_log, flags

__all__ = ["audit_log", "flags"]
