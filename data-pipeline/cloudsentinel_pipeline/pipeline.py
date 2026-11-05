import argparse
import json

import apache_beam as beam
from apache_beam.io.gcp.bigquery import BigQueryDisposition, WriteToBigQuery
from apache_beam.io.gcp.pubsub import ReadFromPubSub, WriteToPubSub
from apache_beam.io.textio import WriteToText
from apache_beam.options.pipeline_options import PipelineOptions, StandardOptions

from cloudsentinel_pipeline.transforms import (
    RouteLateEvents,
    ValidateAndNormalize,
    deduplicate_by_event_id,
    window_events,
)

BIGQUERY_SCHEMA = {
    "fields": [
        {"name": "event_id", "type": "STRING", "mode": "REQUIRED"},
        {"name": "event_type", "type": "STRING", "mode": "REQUIRED"},
        {"name": "schema_version", "type": "INTEGER", "mode": "REQUIRED"},
        {"name": "source", "type": "STRING", "mode": "REQUIRED"},
        {"name": "occurred_at", "type": "TIMESTAMP", "mode": "REQUIRED"},
        {"name": "received_at", "type": "TIMESTAMP", "mode": "REQUIRED"},
        {"name": "correlation_id", "type": "STRING", "mode": "NULLABLE"},
        {"name": "idempotency_key", "type": "STRING", "mode": "REQUIRED"},
        {"name": "payload", "type": "JSON", "mode": "REQUIRED"},
        {"name": "normalized", "type": "JSON", "mode": "REQUIRED"},
    ]
}


def _json_bytes(record: dict) -> bytes:
    return json.dumps(record, separators=(",", ":")).encode("utf-8")


def run_pipeline(
    input_subscription: str,
    bigquery_table: str,
    quarantine_prefix: str,
    dead_letter_topic: str,
    *,
    window_seconds: int = 60,
    allowed_lateness_seconds: int = 86_400,
    pipeline_options: PipelineOptions | None = None,
) -> None:
    options = pipeline_options or PipelineOptions(save_main_session=True)
    options.view_as(StandardOptions).streaming = True

    with beam.Pipeline(options=options) as pipeline:
        outputs = (
            pipeline
            | "Read event subscription" >> ReadFromPubSub(subscription=input_subscription)
            | "Validate incoming events" >> ValidateAndNormalize()
        )
        late_outputs = outputs.accepted | "Apply lateness policy" >> RouteLateEvents(
            allowed_lateness_seconds
        )
        windowed_events = window_events(
            late_outputs.accepted, window_seconds, allowed_lateness_seconds
        )
        normalized_events = deduplicate_by_event_id(windowed_events)
        normalized_events | "Write canonical Bronze events" >> WriteToBigQuery(
            bigquery_table,
            schema=BIGQUERY_SCHEMA,
            additional_bq_parameters={
                "timePartitioning": {"type": "DAY", "field": "received_at"},
                "clustering": {"fields": ["event_type", "source"]},
            },
            create_disposition=BigQueryDisposition.CREATE_IF_NEEDED,
            write_disposition=BigQueryDisposition.WRITE_APPEND,
            method=WriteToBigQuery.Method.STREAMING_INSERTS,
        )
        quarantine_records = (
            outputs.quarantine,
            late_outputs.quarantine,
        ) | "Merge quarantine branches" >> beam.Flatten()
        dead_letter_records = (
            outputs.dead_letter,
            late_outputs.dead_letter,
        ) | "Merge dead-letter branches" >> beam.Flatten()
        (
            quarantine_records
            | "Encode quarantined records" >> beam.Map(_json_bytes)
            | (
                "Write restricted quarantine files"
                >> WriteToText(quarantine_prefix, file_name_suffix=".jsonl")
            )
        )
        (
            dead_letter_records
            | "Encode failed event references" >> beam.Map(_json_bytes)
            | ("Publish malformed event references" >> WriteToPubSub(dead_letter_topic))
        )


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(add_help=True)
    parser.add_argument("--input-subscription", required=True)
    parser.add_argument("--bigquery-table", required=True)
    parser.add_argument("--quarantine-prefix", required=True)
    parser.add_argument("--dead-letter-topic", required=True)
    parser.add_argument("--window-seconds", type=int, default=60)
    parser.add_argument("--allowed-lateness-seconds", type=int, default=86_400)
    args, beam_args = parser.parse_known_args(argv)
    options = PipelineOptions(beam_args, save_main_session=True)
    run_pipeline(
        args.input_subscription,
        args.bigquery_table,
        args.quarantine_prefix,
        args.dead_letter_topic,
        window_seconds=args.window_seconds,
        allowed_lateness_seconds=args.allowed_lateness_seconds,
        pipeline_options=options,
    )


if __name__ == "__main__":
    main()
