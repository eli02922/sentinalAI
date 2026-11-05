import json
import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Protocol
from uuid import uuid4

from google.api_core.exceptions import GoogleAPICallError
from google.cloud import pubsub_v1
from sqlalchemy import Engine, or_, select, update
from sqlalchemy.orm import Session, sessionmaker

from cloudsentinel_api.config import Settings
from cloudsentinel_api.database import create_database_engine, create_session_factory
from cloudsentinel_api.models import OutboxEvent

logger = logging.getLogger(__name__)


class EventPublisher(Protocol):
    def publish(self, event: "ClaimedEvent") -> None: ...


@dataclass(frozen=True)
class ClaimedEvent:
    outbox_id: str
    lease_token: str
    event_id: str
    event_json: dict[str, object]
    attempt_count: int


class GooglePubSubPublisher:
    def __init__(self, project_id: str, topic_id: str) -> None:
        self._client = pubsub_v1.PublisherClient()
        self._topic_path = self._client.topic_path(project_id, topic_id)

    def publish(self, event: ClaimedEvent) -> None:
        attributes = {
            "event_id": event.event_id,
            "event_type": str(event.event_json["event_type"]),
            "source": str(event.event_json["source"]),
        }
        future = self._client.publish(
            self._topic_path,
            json.dumps(event.event_json, separators=(",", ":")).encode("utf-8"),
            **attributes,
        )
        future.result(timeout=30)


class OutboxDispatcher:
    def __init__(
        self,
        session_factory: sessionmaker[Session],
        publisher: EventPublisher,
        *,
        batch_size: int = 100,
        lease_seconds: int = 60,
        max_attempts: int = 10,
    ) -> None:
        self._session_factory = session_factory
        self._publisher = publisher
        self._batch_size = batch_size
        self._lease_seconds = lease_seconds
        self._max_attempts = max_attempts

    def dispatch_once(self) -> int:
        events = self._claim_pending()
        for event in events:
            try:
                self._publisher.publish(event)
            except (GoogleAPICallError, TimeoutError) as error:
                self._mark_failed(event, error)
            else:
                self._mark_sent(event)
        return len(events)

    def _claim_pending(self) -> list[ClaimedEvent]:
        now = datetime.now(UTC)
        claimed: list[ClaimedEvent] = []
        with self._session_factory() as session:
            statement = (
                select(OutboxEvent)
                .where(
                    OutboxEvent.status == "pending",
                    OutboxEvent.next_attempt_at <= now,
                    or_(OutboxEvent.claimed_until.is_(None), OutboxEvent.claimed_until <= now),
                )
                .order_by(OutboxEvent.created_at)
                .limit(self._batch_size)
                .with_for_update(skip_locked=True)
            )
            rows = session.scalars(statement).all()
            for row in rows:
                row.lease_token = str(uuid4())
                row.claimed_until = now + timedelta(seconds=self._lease_seconds)
                row.attempt_count += 1
                claimed.append(
                    ClaimedEvent(
                        outbox_id=row.id,
                        lease_token=row.lease_token,
                        event_id=row.event_id,
                        event_json=row.event_json,
                        attempt_count=row.attempt_count,
                    )
                )
            session.commit()
        return claimed

    def _mark_sent(self, event: ClaimedEvent) -> None:
        with self._session_factory() as session:
            session.execute(
                update(OutboxEvent)
                .where(
                    OutboxEvent.id == event.outbox_id,
                    OutboxEvent.lease_token == event.lease_token,
                )
                .values(
                    status="sent",
                    published_at=datetime.now(UTC),
                    claimed_until=None,
                    lease_token=None,
                    last_error=None,
                )
            )
            session.commit()

    def _mark_failed(self, event: ClaimedEvent, error: Exception) -> None:
        now = datetime.now(UTC)
        dead = event.attempt_count >= self._max_attempts
        delay_seconds = min(2 ** (event.attempt_count - 1), 300)
        with self._session_factory() as session:
            session.execute(
                update(OutboxEvent)
                .where(
                    OutboxEvent.id == event.outbox_id,
                    OutboxEvent.lease_token == event.lease_token,
                )
                .values(
                    status="dead" if dead else "pending",
                    next_attempt_at=now + timedelta(seconds=delay_seconds),
                    claimed_until=None,
                    lease_token=None,
                    last_error=f"{type(error).__name__}: {error}"[:512],
                )
            )
            session.commit()
        logger.warning(
            "Outbox publication failed for event_id=%s attempt=%s dead=%s",
            event.event_id,
            event.attempt_count,
            dead,
        )


def build_dispatcher(settings: Settings, engine: Engine | None = None) -> OutboxDispatcher:
    if not settings.pubsub_project_id:
        raise ValueError("CLOUDSENTINEL_PUBSUB_PROJECT_ID is required for the publisher")
    database_engine = engine or create_database_engine(settings.database_url)
    publisher = GooglePubSubPublisher(settings.pubsub_project_id, settings.pubsub_topic_id)
    return OutboxDispatcher(
        create_session_factory(database_engine),
        publisher,
        batch_size=settings.publisher_batch_size,
        lease_seconds=settings.publisher_lease_seconds,
        max_attempts=settings.publisher_max_attempts,
    )


def main() -> None:
    settings = Settings()
    dispatcher = build_dispatcher(settings)
    logger.info("CloudSentinel outbox publisher started")
    while True:
        if dispatcher.dispatch_once() == 0:
            time.sleep(settings.publisher_poll_seconds)


if __name__ == "__main__":
    main()
