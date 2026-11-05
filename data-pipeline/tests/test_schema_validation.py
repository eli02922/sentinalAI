import json

import pytest
from cloudsentinel_pipeline.validation import EventSchemaValidator, InvalidEvent


def payment_event() -> dict[str, object]:
    return {
        "event_id": "evt-payment-1",
        "event_type": "payment.transaction.created",
        "schema_version": 1,
        "source": "payments-gateway-a",
        "occurred_at": "2026-11-05T12:00:00Z",
        "received_at": "2026-11-05T12:00:01Z",
        "idempotency_key": "idem-payment-1",
        "payload": {
            "transaction_id": "txn-1",
            "order_id": "order-1",
            "amount": "19.90",
            "currency": "USD",
            "status": "succeeded",
        },
    }


def test_payload_schema_rejects_missing_required_field() -> None:
    event = payment_event()
    event["payload"].pop("currency")

    with pytest.raises(InvalidEvent) as error:
        EventSchemaValidator().validate_and_normalize(json.dumps(event).encode())
    assert error.value.reason_code == "invalid_payload"


def test_unknown_event_type_is_quarantinable() -> None:
    event = payment_event()
    event["event_type"] = "customer.profile.updated"

    with pytest.raises(InvalidEvent) as error:
        EventSchemaValidator().validate_and_normalize(json.dumps(event).encode())

    assert error.value.reason_code == "unsupported_event_type"
    assert error.value.event_id == "evt-payment-1"
    assert error.value.source == "payments-gateway-a"
