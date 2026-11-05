import apache_beam as beam
from apache_beam.testing.test_pipeline import TestPipeline
from apache_beam.testing.util import assert_that, equal_to
from apache_beam.transforms.window import IntervalWindow
from cloudsentinel_pipeline.transforms import (
    RouteLateEvents,
    deduplicate_by_event_id,
    window_events,
)


def event(event_id: str, received_at: str) -> dict[str, object]:
    return {
        "event_id": event_id,
        "event_type": "payment.transaction.created",
        "schema_version": 1,
        "source": "payments-gateway-a",
        "occurred_at": "2026-11-05T12:00:15Z",
        "received_at": received_at,
        "idempotency_key": f"idem-{received_at}",
        "payload": {},
        "normalized": {},
    }


class ReadEventWindow(beam.DoFn):
    def process(self, item, window=beam.DoFn.WindowParam):
        assert isinstance(window, IntervalWindow)
        yield (item["event_id"], window.start.to_utc_datetime().isoformat())


def test_events_are_deduplicated_in_event_time_windows() -> None:
    events = [
        event("evt-1", "2026-11-05T12:01:00Z"),
        event("evt-1", "2026-11-05T12:01:02Z"),
        event("evt-2", "2026-11-05T12:01:03Z"),
    ]

    with TestPipeline() as pipeline:
        windowed = window_events(pipeline | beam.Create(events), 60, 3_600)
        result = deduplicate_by_event_id(windowed) | beam.ParDo(ReadEventWindow())
        assert_that(
            result,
            equal_to(
                [
                    ("evt-1", "2026-11-05T12:00:00+00:00"),
                    ("evt-2", "2026-11-05T12:00:00+00:00"),
                ]
            ),
        )


def test_events_beyond_lateness_horizon_route_to_quarantine_and_dlq() -> None:
    late_event = event("evt-late", "2026-11-05T12:01:00Z")
    late_event["occurred_at"] = "2026-11-04T12:00:00Z"

    with TestPipeline() as pipeline:
        outputs = (pipeline | beam.Create([late_event])) | RouteLateEvents(3_600)
        assert_that(outputs.accepted, equal_to([]), label="CheckNoAcceptedLateEvent")
        assert_that(
            outputs.quarantine | beam.Map(lambda record: record["reason_code"]),
            equal_to(["event_beyond_allowed_lateness"]),
            label="CheckLateQuarantine",
        )
        assert_that(
            outputs.dead_letter | beam.Map(lambda record: record["reason_code"]),
            equal_to(["event_beyond_allowed_lateness"]),
            label="CheckLateDlq",
        )
