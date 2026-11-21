import json
import re
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

EVENT_TYPE_PATTERN = re.compile(r"^[a-z][a-z0-9_-]*(\.[a-z][a-z0-9_-]*)+$")


class EventEnvelope(BaseModel):
    model_config = ConfigDict(extra="forbid")

    event_id: str = Field(min_length=1, max_length=128)
    event_type: str = Field(min_length=3, max_length=128)
    schema_version: int = Field(ge=1)
    source: str = Field(min_length=1, max_length=64)
    occurred_at: datetime
    correlation_id: str | None = Field(default=None, max_length=128)
    idempotency_key: str = Field(min_length=1, max_length=128)
    payload: dict[str, Any]

    @field_validator("event_type")
    @classmethod
    def validate_event_type(cls, value: str) -> str:
        if not EVENT_TYPE_PATTERN.fullmatch(value):
            raise ValueError("event_type must be a dotted lowercase identifier")
        return value

    @field_validator("occurred_at")
    @classmethod
    def validate_occurred_at(cls, value: datetime) -> datetime:
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("occurred_at must include a timezone")
        return value

    @model_validator(mode="after")
    def validate_payload_size(self) -> "EventEnvelope":
        if len(json.dumps(self.payload, separators=(",", ":")).encode("utf-8")) > 262_144:
            raise ValueError("payload exceeds the 256 KiB limit")
        return self


class AcceptedEvent(BaseModel):
    event_id: str
    status: str = "accepted"
    duplicate: bool = False


class IncidentCreate(BaseModel):
    model_config = ConfigDict(extra="forbid")

    incident_type: str = Field(min_length=3, max_length=128)
    severity: Literal["low", "medium", "high", "critical"]
    pipeline_id: str | None = Field(default=None, max_length=128)
    source_id: str | None = Field(default=None, max_length=64)
    summary: str = Field(min_length=1, max_length=512)
    evidence: dict[str, Any] = Field(default_factory=dict)

    @model_validator(mode="after")
    def validate_evidence_size(self) -> "IncidentCreate":
        if len(json.dumps(self.evidence, separators=(",", ":")).encode("utf-8")) > 65_536:
            raise ValueError("evidence exceeds the 64 KiB limit")
        return self


class IncidentView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    incident_type: str
    severity: str
    status: str
    pipeline_id: str | None
    source_id: str | None
    summary: str
    evidence: dict[str, Any]
    created_at: datetime


class InvestigationResult(BaseModel):
    model_config = ConfigDict(extra="forbid")

    observed_facts: list[str] = Field(max_length=30)
    hypotheses: list[str] = Field(max_length=20)
    recommended_actions: list[str] = Field(max_length=20)
    recovery_steps: list[str] = Field(max_length=20)
    affected_record_count: int = Field(ge=0)
    requires_human_approval: bool


class InvestigationView(InvestigationResult):
    model_config = ConfigDict(from_attributes=True)

    id: str
    incident_id: str
    created_at: datetime


class RecoveryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    investigation_id: str = Field(min_length=36, max_length=36)
    action: Literal["replay_dead_letter", "retry_dataflow_job"]
    rationale: str = Field(min_length=1, max_length=512)
    max_attempts: int = Field(ge=1, le=5)
    batch_size: int = Field(ge=1, le=1000)


class RecoveryDecision(BaseModel):
    model_config = ConfigDict(extra="forbid")

    decision: Literal["approve", "reject"]
    note: str | None = Field(default=None, max_length=512)


class RecoveryView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    incident_id: str
    investigation_id: str
    action: str
    rationale: str
    max_attempts: int
    batch_size: int
    status: str
    requested_by: str
    approved_by: str | None
    decision_note: str | None
    created_at: datetime
    decided_at: datetime | None


class IncidentDetail(IncidentView):
    investigations: list[InvestigationView] = Field(default_factory=list)
    recovery_executions: list[RecoveryView] = Field(default_factory=list)


class AuditView(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    actor_id: str
    action: str
    target_id: str
    details: dict[str, Any]
    created_at: datetime


class OperationsSummary(BaseModel):
    incidents: dict[str, int]
    investigations: int
    recovery_executions: dict[str, int]
    audit_records: int
