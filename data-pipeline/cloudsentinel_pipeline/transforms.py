from datetime import datetime

import apache_beam as beam
from apache_beam import DoFn, PTransform, pvalue
from apache_beam.metrics import Metrics
from apache_beam.transforms.core import CombineFn
from apache_beam.transforms.trigger import (
    AccumulationMode,
    AfterProcessingTime,
    AfterWatermark,
)
from apache_beam.transforms.window import FixedWindows, TimestampedValue

from cloudsentinel_pipeline.validation import EventSchemaValidator, InvalidEvent


class _ValidateAndNormalizeDoFn(DoFn):
    def setup(self) -> None:
        self._validator = EventSchemaValidator()
        self._accepted = Metrics.counter(self.__class__, "accepted_events")
        self._quarantined = Metrics.counter(self.__class__, "quarantined_events")

    def process(self, raw: bytes):
        try:
            event = self._validator.validate_and_normalize(raw)
        except InvalidEvent as error:
            self._quarantined.inc()
            yield pvalue.TaggedOutput("quarantine", error.quarantine_record(raw))
            yield pvalue.TaggedOutput("dead_letter", error.dead_letter_record())
        else:
            self._accepted.inc()
            yield event


class ValidateAndNormalize(PTransform):
    def expand(self, messages):
        return messages | "Validate and normalize envelope" >> beam.ParDo(
            _ValidateAndNormalizeDoFn()
        ).with_outputs("quarantine", "dead_letter", main="accepted")


class _RouteLateEventsDoFn(DoFn):
    def __init__(self, allowed_lateness_seconds: int) -> None:
        self._allowed_lateness_seconds = allowed_lateness_seconds

    def setup(self) -> None:
        self._late_events = Metrics.counter(self.__class__, "events_beyond_allowed_lateness")

    def process(self, event: dict):
        occurred_at = datetime.fromisoformat(event["occurred_at"])
        received_at = datetime.fromisoformat(event["received_at"])
        lateness_seconds = (received_at - occurred_at).total_seconds()
        if lateness_seconds > self._allowed_lateness_seconds:
            self._late_events.inc()
            reference = {
                "event_id": event["event_id"],
                "source": event["source"],
                "event_type": event["event_type"],
                "reason_code": "event_beyond_allowed_lateness",
            }
            yield pvalue.TaggedOutput(
                "quarantine",
                {
                    **reference,
                    "detail": "event age exceeds the configured replay horizon",
                    "raw_event": event,
                },
            )
            yield pvalue.TaggedOutput("dead_letter", reference)
        else:
            yield event


class RouteLateEvents(PTransform):
    def __init__(self, allowed_lateness_seconds: int) -> None:
        self._allowed_lateness_seconds = allowed_lateness_seconds

    def expand(self, events):
        return events | "Route events outside replay horizon" >> beam.ParDo(
            _RouteLateEventsDoFn(self._allowed_lateness_seconds)
        ).with_outputs("quarantine", "dead_letter", main="accepted")


def _event_timestamp(event: dict) -> TimestampedValue:
    occurred_at = datetime.fromisoformat(event["occurred_at"])
    return TimestampedValue(event, occurred_at.timestamp())


def window_events(events, window_seconds: int, allowed_lateness_seconds: int):
    return (
        events
        | "Assign source event time" >> beam.Map(_event_timestamp)
        | "Window by event time"
        >> beam.WindowInto(
            FixedWindows(window_seconds),
            trigger=AfterWatermark(late=AfterProcessingTime(30)),
            accumulation_mode=AccumulationMode.DISCARDING,
            allowed_lateness=allowed_lateness_seconds,
        )
    )


class _SelectCanonicalEvent(CombineFn):
    def __init__(self) -> None:
        self._duplicates = Metrics.counter(self.__class__, "duplicate_events")

    def create_accumulator(self):
        return None, 0

    def add_input(self, accumulator, event: dict):
        current, count = accumulator
        if current is None or event["received_at"] < current["received_at"]:
            current = event
        return current, count + 1

    def merge_accumulators(self, accumulators):
        candidates = [item for item in accumulators if item[0] is not None]
        if not candidates:
            return None, 0
        current = min(candidates, key=lambda item: item[0]["received_at"])[0]
        return current, sum(item[1] for item in candidates)

    def extract_output(self, accumulator):
        event, count = accumulator
        self._duplicates.inc(max(0, count - 1))
        return event


def deduplicate_by_event_id(events):
    return (
        events
        | "Key by source and event ID"
        >> beam.Map(lambda event: ((event["source"], event["event_id"]), event))
        | "Deduplicate within event-time window" >> beam.CombinePerKey(_SelectCanonicalEvent())
        | "Drop event key" >> beam.Values()
    )
