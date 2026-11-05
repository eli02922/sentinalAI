import json
import re
from datetime import datetime
from typing import Any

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
