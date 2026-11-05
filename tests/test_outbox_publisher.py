from datetime import UTC, datetime

from cloudsentinel_api.database import create_session_factory, initialize_database
from cloudsentinel_api.ingestion import persist_event
from cloudsentinel_api.models import OutboxEvent
from cloudsentinel_api.publisher import ClaimedEvent, OutboxDispatcher
from cloudsentinel_api.schemas import EventEnvelope
from google.api_core.exceptions import GoogleAPICallError
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool


class FakePublisher:
    def __init__(self, fail: bool = False) -> None:
        self.fail = fail
        self.published: list[ClaimedEvent] = []

    def publish(self, event: ClaimedEvent) -> None:
        if self.fail:
            raise GoogleAPICallError("temporary publish failure")
        self.published.append(event)


def create_database() -> tuple[object, Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    initialize_database(engine)
    session = Session(engine)
    event = EventEnvelope.model_validate(
        {
            "event_id": "evt-publish-1",
            "event_type": "orders.order.created",
            "schema_version": 1,
            "source": "commerce-a",
            "occurred_at": "2026-11-05T12:00:00Z",
            "idempotency_key": "idem-publish-1",
            "payload": {"order_id": "order-1"},
        }
    )
    persist_event(session, "commerce-a", event)
    return create_session_factory(engine), session


def test_dispatcher_marks_sent_only_after_publish_acknowledgment() -> None:
    session_factory, session = create_database()
    publisher = FakePublisher()
    dispatcher = OutboxDispatcher(session_factory, publisher)

    assert dispatcher.dispatch_once() == 1
    row = session.scalar(select(OutboxEvent))
    assert row.status == "sent"
    assert row.published_at is not None
    assert row.attempt_count == 1
    assert len(publisher.published) == 1


def test_dispatcher_retries_failures_and_marks_exhausted_events_dead() -> None:
    session_factory, session = create_database()
    dispatcher = OutboxDispatcher(session_factory, FakePublisher(fail=True), max_attempts=2)

    assert dispatcher.dispatch_once() == 1
    row = session.scalar(select(OutboxEvent))
    assert row.status == "pending"
    assert row.attempt_count == 1
    assert row.last_error.startswith("GoogleAPICallError")

    row.next_attempt_at = datetime(2000, 1, 1, tzinfo=UTC)
    session.commit()
    assert dispatcher.dispatch_once() == 1
    session.refresh(row)

    assert row.status == "dead"
    assert row.attempt_count == 2
    assert row.claimed_until is None
