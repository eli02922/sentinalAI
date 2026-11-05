import json

import apache_beam as beam
from apache_beam.testing.test_pipeline import TestPipeline
from apache_beam.testing.util import assert_that
from cloudsentinel_pipeline.transforms import ValidateAndNormalize
from cloudsentinel_pipeline.validation import EventSchemaValidator


def valid_payment_event() -> dict[str, object]:
    return {
        "event_id": "evt-payment-1",
        "event_type": "payment.transaction.created",
        "schema_version": 1,
        "source": "payments-gateway-a",
        "occurred_at": "2026-11-05T12:00:00-05:00",
        "received_at": "2026-11-05T17:00:01Z",
        "idempotency_key": "idem-payment-1",
        "payload": {
            "transaction_id": "txn-1",
            "order_id": "order-1",
            "amount": "19.90",
            "currency": "USD",
            "status": "succeeded",
        },
    }


def test_validator_normalizes_timestamps_and_decimal_strings() -> None:
    result = EventSchemaValidator().validate_and_normalize(
        json.dumps(valid_payment_event()).encode("utf-8")
    )

    assert result["occurred_at"] == "2026-11-05T17:00:00Z"
    assert result["normalized"]["amount"] == "19.9"


def test_beam_transform_routes_bad_events_to_quarantine_and_dlq() -> None:
    valid = json.dumps(valid_payment_event()).encode("utf-8")
    invalid = b"not-json"

    with TestPipeline() as pipeline:
        outputs = (pipeline | beam.Create([valid, invalid])) | ValidateAndNormalize()
        assert_that(outputs.accepted, lambda values: _assert_valid(values), label="CheckAccepted")
        assert_that(
            outputs.quarantine,
            lambda values: _assert_quarantine(values),
            label="CheckQuarantine",
        )
        assert_that(
            outputs.dead_letter,
            lambda values: _assert_dead_letter(values),
            label="CheckDeadLetter",
        )


def _assert_valid(values: list[dict[str, object]]) -> None:
    assert len(values) == 1
    assert values[0]["event_id"] == "evt-payment-1"
    assert values[0]["normalized"]["currency"] == "USD"


def _assert_quarantine(values: list[dict[str, object]]) -> None:
    assert len(values) == 1
    assert values[0]["reason_code"] == "invalid_json"
    assert values[0]["raw_data_base64"]


def _assert_dead_letter(values: list[dict[str, object]]) -> None:
    assert len(values) == 1
    assert values[0]["reason_code"] == "invalid_json"
