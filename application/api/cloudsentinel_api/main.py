from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import Engine, update
from sqlalchemy.orm import Session

from cloudsentinel_api.auth import authenticate_source, require_operator_role
from cloudsentinel_api.config import Settings, get_settings
from cloudsentinel_api.database import (
    check_database,
    create_database_engine,
    create_session_factory,
    get_db,
)
from cloudsentinel_api.ingestion import IngestionConflict, persist_event
from cloudsentinel_api.models import (
    AuditRecord,
    Incident,
    InvestigationReport,
    RecoveryExecution,
    utc_now,
)
from cloudsentinel_api.rate_limit import RateLimitExceeded, enforce_source_rate_limit
from cloudsentinel_api.schemas import (
    AcceptedEvent,
    EventEnvelope,
    IncidentCreate,
    IncidentView,
    InvestigationResult,
    InvestigationView,
    RecoveryDecision,
    RecoveryRequest,
    RecoveryView,
)

SENSITIVE_EVIDENCE_KEYS = (
    "password",
    "secret",
    "token",
    "api_key",
    "authorization",
    "email",
    "phone",
    "card",
    "ssn",
)


def redact_evidence(value):
    if isinstance(value, dict):
        return {
            key: "[REDACTED]"
            if any(sensitive in key.lower() for sensitive in SENSITIVE_EVIDENCE_KEYS)
            else redact_evidence(item)
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact_evidence(item) for item in value]
    return value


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

    @app.post("/v1/incidents", response_model=IncidentView, status_code=status.HTTP_201_CREATED)
    def create_incident(
        incident: IncidentCreate,
        operator_id: Annotated[str, Depends(require_operator_role("incident-manager"))],
        session: Annotated[Session, Depends(get_db)],
    ) -> Incident:
        record = Incident(
            **incident.model_dump(exclude={"evidence"}), evidence=redact_evidence(incident.evidence)
        )
        session.add(record)
        session.flush()
        session.add(
            AuditRecord(
                actor_id=operator_id,
                action="incident.created",
                target_id=record.id,
                details={"severity": record.severity},
            )
        )
        session.commit()
        session.refresh(record)
        return record

    @app.post(
        "/v1/incidents/{incident_id}/investigations",
        response_model=InvestigationView,
        status_code=status.HTTP_201_CREATED,
    )
    def record_investigation(
        incident_id: str,
        result: InvestigationResult,
        operator_id: Annotated[str, Depends(require_operator_role("investigator"))],
        session: Annotated[Session, Depends(get_db)],
    ) -> InvestigationReport:
        incident = session.get(Incident, incident_id)
        if incident is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
        report = InvestigationReport(incident_id=incident_id, **result.model_dump())
        incident.status = "investigating"
        session.add(report)
        session.flush()
        session.add(
            AuditRecord(
                actor_id=operator_id,
                action="investigation.recorded",
                target_id=report.id,
                details={"incident_id": incident_id},
            )
        )
        session.commit()
        session.refresh(report)
        return report

    @app.post(
        "/v1/incidents/{incident_id}/recovery-requests",
        response_model=RecoveryView,
        status_code=status.HTTP_201_CREATED,
    )
    def request_recovery(
        incident_id: str,
        request: RecoveryRequest,
        operator_id: Annotated[str, Depends(require_operator_role("incident-manager"))],
        session: Annotated[Session, Depends(get_db)],
    ) -> RecoveryExecution:
        incident = session.get(Incident, incident_id)
        report = session.get(InvestigationReport, request.investigation_id)
        if incident is None or report is None or report.incident_id != incident_id:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident or investigation not found")
        if not report.requires_human_approval:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Investigation does not recommend an approval-gated recovery",
            )
        execution = RecoveryExecution(
            incident_id=incident_id,
            **request.model_dump(),
            requested_by=operator_id,
            status="pending_approval",
        )
        session.add(execution)
        session.flush()
        session.add(
            AuditRecord(
                actor_id=operator_id,
                action="recovery.requested",
                target_id=execution.id,
                details={"action": execution.action, "batch_size": execution.batch_size},
            )
        )
        session.commit()
        session.refresh(execution)
        return execution

    @app.post("/v1/recovery-executions/{execution_id}/decision", response_model=RecoveryView)
    def decide_recovery(
        execution_id: str,
        decision: RecoveryDecision,
        operator_id: Annotated[str, Depends(require_operator_role("recovery-approver"))],
        session: Annotated[Session, Depends(get_db)],
    ) -> RecoveryExecution:
        execution = session.get(RecoveryExecution, execution_id)
        if execution is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Recovery request not found")
        if execution.status != "pending_approval":
            raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail="Recovery request already decided")
        if execution.requested_by == operator_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Recovery requests must be approved by a different operator",
            )
        now = utc_now()
        changed = session.execute(
            update(RecoveryExecution)
            .where(
                RecoveryExecution.id == execution_id,
                RecoveryExecution.status == "pending_approval",
            )
            .values(
                status="approved" if decision.decision == "approve" else "rejected",
                approved_by=operator_id,
                decision_note=decision.note,
                decided_at=now,
            )
        )
        if changed.rowcount != 1:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT, detail="Recovery request already decided"
            )
        session.add(
            AuditRecord(
                actor_id=operator_id,
                action="recovery.approved" if decision.decision == "approve" else "recovery.rejected",
                target_id=execution.id,
                details={"decision": decision.decision},
            )
        )
        session.commit()
        session.refresh(execution)
        return execution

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
