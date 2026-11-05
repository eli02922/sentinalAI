from datetime import UTC, datetime, timedelta

from sqlalchemy import case
from sqlalchemy.dialects.postgresql import insert as postgres_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.orm import Session

from cloudsentinel_api.models import SourceRateLimit


class RateLimitExceeded(Exception):
    pass


def enforce_source_rate_limit(
    session: Session,
    source_id: str,
    requests_per_window: int,
    window_seconds: int,
) -> None:
    now = datetime.now(UTC)
    cutoff = now - timedelta(seconds=window_seconds)
    dialect_name = session.get_bind().dialect.name
    if dialect_name == "postgresql":
        insert = postgres_insert
    elif dialect_name == "sqlite":
        insert = sqlite_insert
    else:
        raise RuntimeError(f"Unsupported rate-limit database dialect: {dialect_name}")

    statement = (
        insert(SourceRateLimit)
        .values(source_id=source_id, window_start=now, request_count=1)
        .on_conflict_do_update(
            index_elements=[SourceRateLimit.source_id],
            set_={
                "window_start": case(
                    (SourceRateLimit.window_start <= cutoff, now),
                    else_=SourceRateLimit.window_start,
                ),
                "request_count": case(
                    (SourceRateLimit.window_start <= cutoff, 1),
                    else_=SourceRateLimit.request_count + 1,
                ),
            },
        )
        .returning(SourceRateLimit.request_count)
    )
    request_count = session.execute(statement).scalar_one()
    session.commit()
    if request_count > requests_per_window:
        raise RateLimitExceeded
