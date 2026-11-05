from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import Engine
from sqlalchemy.orm import Session

from cloudsentinel_api.auth import authenticate_source
from cloudsentinel_api.config import Settings, get_settings
from cloudsentinel_api.database import (
    check_database,
    create_database_engine,
    create_session_factory,
    get_db,
)
from cloudsentinel_api.ingestion import IngestionConflict, persist_event
from cloudsentinel_api.rate_limit import RateLimitExceeded, enforce_source_rate_limit
from cloudsentinel_api.schemas import AcceptedEvent, EventEnvelope


def create_app(settings: Settings | None = None, engine: Engine | None = None) -> FastAPI:
    app = FastAPI(title="CloudSentinel API", version="0.1.0")
    app.state.settings = settings or Settings()
    app.state.engine = engine or create_database_engine(app.state.settings.database_url)
    app.state.session_factory = create_session_factory(app.state.engine)

    @app.get("/healthz", include_in_schema=False)
    def healthcheck() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/readyz", include_in_schema=False)
    def readiness() -> dict[str, str]:
        try:
            check_database(app.state.engine)
        except Exception as error:
            raise HTTPException(status_code=status.HTTP_503_SERVICE_UNAVAILABLE) from error
        return {"status": "ready"}

    @app.post("/v1/events", response_model=AcceptedEvent, status_code=status.HTTP_202_ACCEPTED)
    def ingest_event(
        event: EventEnvelope,
        source_id: Annotated[str, Depends(authenticate_source)],
        session: Annotated[Session, Depends(get_db)],
        current_settings: Annotated[Settings, Depends(get_settings)],
    ) -> AcceptedEvent:
        try:
            enforce_source_rate_limit(
                session,
                source_id,
                current_settings.ingestion_rate_limit_per_window,
                current_settings.rate_limit_window_seconds,
            )
        except RateLimitExceeded as error:
            raise HTTPException(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                detail="Source rate limit exceeded",
                headers={"Retry-After": str(current_settings.rate_limit_window_seconds)},
            ) from error

        try:
            created = persist_event(session, source_id, event)
        except IngestionConflict as error:
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(error)) from error

        return AcceptedEvent(event_id=event.event_id, duplicate=not created)

    return app


app = create_app()
