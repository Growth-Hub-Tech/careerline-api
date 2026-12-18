"""Billing's pure parts: invoice numbers, usage keys, and reading the provider's webhooks."""

import hashlib
import hmac
import json

from app.billing import catalogue, invoices
from app.billing.entitlements import invitation_key
from app.billing.providers import get_provider, paystack


def test_invoice_numbers_carry_the_year_and_a_padded_sequence():
    assert invoices.number_for(2026, 123) == "CL-2026-000123"
    assert invoices.number_for(2027, 1234567) == "CL-2027-1234567"


def test_usage_and_ledger_keys():
    assert catalogue.ai_usage_key("candidate_summary") == "ai:candidate_summary"
    assert invitation_key(42) == "invitation:42"


def test_the_signature_is_the_hmac_of_the_raw_body():
    body = b'{"event":"charge.success"}'
    good = hmac.new(b"secret", body, hashlib.sha512).hexdigest()
    assert paystack.valid_signature(body, good, "secret")
    assert not paystack.valid_signature(body, good, "other-secret")
    assert not paystack.valid_signature(body + b" ", good, "secret")
    assert not paystack.valid_signature(body, None, "secret")


def test_a_charge_event_names_its_payment_and_transaction():
    body = json.dumps(
        {
            "event": "charge.success",
            "data": {
                "id": 77,
                "reference": "cl_abc",
                "status": "success",
                "amount": 500000,
                "currency": "NGN",
                "channel": "card",
            },
        }
    ).encode()
    event = paystack.parse_event(body)
    assert (event.kind, event.event_id, event.reference) == ("charge_success", "77", "cl_abc")
    assert event.transaction is not None and event.transaction.amount == 500000


def test_a_refund_event_names_the_payment_it_gives_back():
    nested = {"event": "refund.processed", "data": {"id": 9, "transaction": {"reference": "cl_x"}}}
    flat = {"event": "refund.failed", "data": {"id": 10, "transaction_reference": "cl_y"}}
    processed = paystack.parse_event(json.dumps(nested).encode())
    failed = paystack.parse_event(json.dumps(flat).encode())
    assert (processed.kind, processed.reference, processed.transaction) == (
        "refund_processed",
        "cl_x",
        None,
    )
    assert (failed.kind, failed.reference) == ("refund_failed", "cl_y")


def test_an_unknown_event_is_other_and_a_body_without_an_id_gets_a_stable_one():
    body = json.dumps({"event": "transfer.success", "data": {}}).encode()
    event = paystack.parse_event(body)
    assert event.kind == "other" and event.reference is None
    assert event.event_id == paystack.parse_event(body).event_id


def test_the_default_provider_is_paystack():
    assert get_provider().NAME == "paystack"
