import hashlib
import json
from base64 import b64encode
from datetime import UTC, datetime
from decimal import Decimal
from importlib.resources import files
from typing import Any

from jsonschema import Draft202012Validator, FormatChecker, ValidationError

EVENT_SCHEMA_FILES = {
    "payment.transaction.created": "payment_transaction_created_v1.json",
    "orders.order.created": "orders_order_created_v1.json",
    "inventory.stock.adjusted": "inventory_stock_adjusted_v1.json",
    "shipping.shipment.updated": "shipping_shipment_updated_v1.json",
}


class InvalidEvent(ValueError):
    def __init__(self, reason_code: str, detail: str, event: dict[str, Any] | None = None):
        super().__init__(detail)
        event = event or {}
        self.reason_code = reason_code
        self.detail = detail[:256]
        self.event_id = event.get("event_id") if isinstance(event.get("event_id"), str) else None
        self.source = event.get("source") if isinstance(event.get("source"), str) else None
        self.event_type = (
            event.get("event_type") if isinstance(event.get("event_type"), str) else None
        )

    def quarantine_record(self, raw: bytes) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "source": self.source,
            "event_type": self.event_type,
            "reason_code": self.reason_code,
            "detail": self.detail,
            "raw_sha256": hashlib.sha256(raw).hexdigest(),
            "raw_data_base64": b64encode(raw).decode("ascii"),
            "quarantined_at": datetime.now(UTC).isoformat().replace("+00:00", "Z"),
        }

    def dead_letter_record(self) -> dict[str, Any]:
        return {
            "event_id": self.event_id,
            "source": self.source,
            "event_type": self.event_type,
            "reason_code": self.reason_code,
            "detail": self.detail,
        }


def _load_schema(filename: str) -> dict[str, Any]:
    schema_path = files("cloudsentinel_pipeline.schemas").joinpath(filename)
    schema = json.loads(schema_path.read_text(encoding="utf-8"))
    Draft202012Validator.check_schema(schema)
    return schema


class EventSchemaValidator:
    def __init__(self) -> None:
        self._envelope = Draft202012Validator(
            _load_schema("event_envelope_v1.json"), format_checker=FormatChecker()
        )
        self._payload_validators = {
            event_type: Draft202012Validator(_load_schema(filename))
            for event_type, filename in EVENT_SCHEMA_FILES.items()
        }

    def validate_and_normalize(self, raw: bytes) -> dict[str, Any]:
        if len(raw) > 300_000:
            raise InvalidEvent("event_too_large", "encoded event exceeds the 300 KiB limit")
        try:
            event = json.loads(raw)
        except (UnicodeDecodeError, json.JSONDecodeError) as error:
            raise InvalidEvent("invalid_json", "message is not valid UTF-8 JSON") from error
        if not isinstance(event, dict):
            raise InvalidEvent("invalid_envelope", "event envelope must be a JSON object")

        try:
            self._envelope.validate(event)
        except ValidationError as error:
            field = ".".join(str(part) for part in error.absolute_path) or "envelope"
            detail = f"{field} failed {error.validator or 'schema'} validation"
            raise InvalidEvent("invalid_envelope", detail, event) from error

        event_type = event["event_type"]
        payload_validator = self._payload_validators.get(event_type)
        if payload_validator is None:
            raise InvalidEvent(
                "unsupported_event_type", "no v1 payload schema is registered", event
            )
        try:
            payload_validator.validate(event["payload"])
        except ValidationError as error:
            field = ".".join(str(part) for part in error.absolute_path) or "payload"
            detail = f"{field} failed {error.validator or 'schema'} validation"
            raise InvalidEvent("invalid_payload", detail, event) from error

        normalized = dict(event)
        normalized["occurred_at"] = _normalize_timestamp(event["occurred_at"])
        normalized["received_at"] = _normalize_timestamp(event["received_at"])
        normalized["normalized"] = _normalize_payload(event_type, event["payload"])
        return normalized


def _normalize_timestamp(value: str) -> str:
    parsed = datetime.fromisoformat(value)
    return parsed.astimezone(UTC).isoformat().replace("+00:00", "Z")


def _normalize_payload(event_type: str, payload: dict[str, Any]) -> dict[str, Any]:
    if event_type == "payment.transaction.created":
        return {
            "transaction_id": payload["transaction_id"],
            "order_id": payload["order_id"],
            "amount": format(Decimal(payload["amount"]).normalize(), "f"),
            "currency": payload["currency"],
            "status": payload["status"],
        }
    if event_type == "orders.order.created":
        return {
            "order_id": payload["order_id"],
            "item_count": sum(item["quantity"] for item in payload["items"]),
            "order_total": format(
                sum(
                    Decimal(item["unit_price"]) * item["quantity"] for item in payload["items"]
                ).normalize(),
                "f",
            ),
        }
    if event_type == "inventory.stock.adjusted":
        return {
            "sku": payload["sku"],
            "location_id": payload["location_id"],
            "quantity_delta": payload["quantity_delta"],
            "reason": payload["reason"],
        }
    return {
        "shipment_id": payload["shipment_id"],
        "order_id": payload["order_id"],
        "carrier": payload["carrier"],
        "status": payload["status"],
    }
