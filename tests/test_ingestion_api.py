from cloudsentinel_api.config import Settings
from cloudsentinel_api.database import initialize_database
from cloudsentinel_api.main import create_app
from cloudsentinel_api.models import IdempotencyRecord, OutboxEvent
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

API_KEY = "local-test-api-key"
SOURCE_ID = "payments-gateway-a"


def create_client(rate_limit: int = 1000) -> tuple[TestClient, Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    initialize_database(engine)
    settings = Settings(
        source_api_keys={SOURCE_ID: SecretStr(API_KEY)},
        ingestion_rate_limit_per_window=rate_limit,
    )
    client = TestClient(create_app(settings, engine))
    return client, Session(engine)


def event_payload(**overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "event_id": "evt-123",
        "event_type": "payment.transaction.created",
        "schema_version": 1,
        "source": SOURCE_ID,
        "occurred_at": "2026-11-05T12:00:00Z",
        "idempotency_key": "idem-123",
        "payload": {"transaction_id": "txn-456", "amount": "19.95"},
    }
    payload.update(overrides)
    return payload


def request_headers() -> dict[str, str]:
    return {"X-Source-Id": SOURCE_ID, "X-API-Key": API_KEY}


def test_ingestion_cors_preflight_allows_dashboard_source_credentials() -> None:
    client, _ = create_client()
    response = client.options(
        "/v1/events",
        headers={
            "Origin": "http://127.0.0.1:4173",
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-source-id,x-api-key",
        },
    )

    assert response.status_code == 200
    assert response.headers["access-control-allow-origin"] == "http://127.0.0.1:4173"
    assert "x-source-id" in response.headers["access-control-allow-headers"].lower()
    assert "x-api-key" in response.headers["access-control-allow-headers"].lower()


def count_records(session: Session, model: type[OutboxEvent] | type[IdempotencyRecord]) -> int:
    return session.scalar(select(func.count()).select_from(model)) or 0


def test_ingestion_commits_outbox_and_idempotency_before_accepting() -> None:
    client, session = create_client()
    response = client.post("/v1/events", headers=request_headers(), json=event_payload())

    assert response.status_code == 202
    assert response.json()["duplicate"] is False
    assert count_records(session, OutboxEvent) == 1
    assert count_records(session, IdempotencyRecord) == 1
    assert session.scalar(select(OutboxEvent)).event_json["received_at"]


def test_ingestion_returns_duplicate_for_identical_retry() -> None:
    client, session = create_client()
    first = client.post("/v1/events", headers=request_headers(), json=event_payload())
    retry = client.post("/v1/events", headers=request_headers(), json=event_payload())

    assert first.status_code == 202
    assert retry.status_code == 202
    assert retry.json()["duplicate"] is True
    assert count_records(session, OutboxEvent) == 1
    assert count_records(session, IdempotencyRecord) == 1


def test_ingestion_rejects_reused_key_with_different_body() -> None:
    client, session = create_client()
    client.post("/v1/events", headers=request_headers(), json=event_payload())
    conflict = client.post(
        "/v1/events",
        headers=request_headers(),
        json=event_payload(payload={"transaction_id": "different"}),
    )

    assert conflict.status_code == 409
    assert count_records(session, OutboxEvent) == 1
    assert count_records(session, IdempotencyRecord) == 1


def test_ingestion_rejects_reused_event_id_without_partial_records() -> None:
    client, session = create_client()
    client.post("/v1/events", headers=request_headers(), json=event_payload())
    conflict = client.post(
        "/v1/events",
        headers=request_headers(),
        json=event_payload(idempotency_key="new-key"),
    )

    assert conflict.status_code == 409
    assert count_records(session, OutboxEvent) == 1
    assert count_records(session, IdempotencyRecord) == 1


def test_ingestion_rejects_source_mismatch_and_missing_auth() -> None:
    client, _ = create_client()
    mismatch = client.post(
        "/v1/events", headers=request_headers(), json=event_payload(source="other-source")
    )
    missing_auth = client.post("/v1/events", json=event_payload())

    assert mismatch.status_code == 409
    assert missing_auth.status_code == 401


def test_ingestion_enforces_configured_source_rate_limit() -> None:
    client, session = create_client(rate_limit=1)
    first = client.post("/v1/events", headers=request_headers(), json=event_payload())
    limited = client.post(
        "/v1/events",
        headers=request_headers(),
        json=event_payload(event_id="evt-124", idempotency_key="idem-124"),
    )

    assert first.status_code == 202
    assert limited.status_code == 429
    assert limited.headers["retry-after"] == "60"
    assert count_records(session, OutboxEvent) == 1
