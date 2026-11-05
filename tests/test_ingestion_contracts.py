from datetime import UTC, datetime

import pytest
from cloudsentinel_api.auth import authenticate_source
from cloudsentinel_api.config import Settings
from cloudsentinel_api.schemas import EventEnvelope
from pydantic import SecretStr, ValidationError


def valid_event() -> dict[str, object]:
    return {
        "event_id": "evt-123",
        "event_type": "payment.transaction.created",
        "schema_version": 1,
        "source": "payments-gateway-a",
        "occurred_at": datetime.now(UTC).isoformat(),
        "idempotency_key": "idem-123",
        "payload": {"transaction_id": "txn-456", "amount": "19.95"},
    }


def test_event_envelope_accepts_timezone_aware_event() -> None:
    event = EventEnvelope.model_validate(valid_event())

    assert event.event_id == "evt-123"
    assert event.occurred_at.utcoffset() is not None


@pytest.mark.parametrize(
    ("field", "value"),
    [
        ("event_type", "Invalid Event"),
        ("occurred_at", "2026-11-05T12:00:00"),
        ("unexpected", "field"),
    ],
)
def test_event_envelope_rejects_malformed_values(field: str, value: object) -> None:
    data = valid_event()
    data[field] = value

    with pytest.raises(ValidationError):
        EventEnvelope.model_validate(data)


def test_event_envelope_rejects_payload_over_limit() -> None:
    data = valid_event()
    data["payload"] = {"value": "x" * 262_145}

    with pytest.raises(ValidationError, match="256 KiB"):
        EventEnvelope.model_validate(data)


def test_source_authentication_checks_configured_key() -> None:
    settings = Settings(source_api_keys={"payments-gateway-a": SecretStr("test-secret")})

    assert (
        authenticate_source(settings, "payments-gateway-a", "test-secret") == "payments-gateway-a"
    )


@pytest.mark.parametrize(
    ("source_id", "api_key"),
    [
        (None, "test-secret"),
        ("payments-gateway-a", None),
        ("unknown", "test-secret"),
        ("payments-gateway-a", "wrong"),
    ],
)
def test_source_authentication_rejects_invalid_credentials(
    source_id: str | None, api_key: str | None
) -> None:
    settings = Settings(source_api_keys={"payments-gateway-a": SecretStr("test-secret")})

    with pytest.raises(Exception) as error:
        authenticate_source(settings, source_id, api_key)

    assert getattr(error.value, "status_code", None) == 401
