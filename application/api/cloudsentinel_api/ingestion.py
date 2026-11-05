import hashlib
import json
from datetime import UTC, datetime

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from cloudsentinel_api.models import IdempotencyRecord, OutboxEvent
from cloudsentinel_api.schemas import EventEnvelope


class IngestionConflict(Exception):
    pass


def persist_event(session: Session, source_id: str, event: EventEnvelope) -> bool:
    if event.source != source_id:
        raise IngestionConflict("event source does not match authenticated source")

    canonical_event = event.model_dump(mode="json")
    payload_bytes = json.dumps(canonical_event, sort_keys=True, separators=(",", ":")).encode()
    payload_sha256 = hashlib.sha256(payload_bytes).hexdigest()
    existing = session.scalar(
        select(IdempotencyRecord).where(
            IdempotencyRecord.source_id == source_id,
            IdempotencyRecord.idempotency_key == event.idempotency_key,
        )
    )
    if existing is not None:
        if existing.payload_sha256 != payload_sha256:
            raise IngestionConflict("idempotency key was already used for a different event")
        return False

    received_at = datetime.now(UTC)
    outbox_event = OutboxEvent(
        source_id=source_id,
        event_id=event.event_id,
        event_json={**canonical_event, "received_at": received_at.isoformat()},
    )
    try:
        session.add(outbox_event)
        session.flush()
        session.add(
            IdempotencyRecord(
                source_id=source_id,
                idempotency_key=event.idempotency_key,
                payload_sha256=payload_sha256,
                outbox_event_id=outbox_event.id,
            )
        )
        session.commit()
    except IntegrityError:
        session.rollback()
        existing = session.scalar(
            select(IdempotencyRecord).where(
                IdempotencyRecord.source_id == source_id,
                IdempotencyRecord.idempotency_key == event.idempotency_key,
            )
        )
        if existing is not None:
            if existing.payload_sha256 == payload_sha256:
                return False
            raise IngestionConflict("idempotency key was already used for a different event")
        raise IngestionConflict("event_id was already accepted for this source")

    return True
