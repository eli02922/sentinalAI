from __future__ import annotations

import argparse
import concurrent.futures
import json
import statistics
import time
import urllib.error
import urllib.request
import uuid


def send_request(url: str, source_id: str, api_key: str) -> tuple[int, float]:
    event_id = str(uuid.uuid4())
    body = {
        "version": "1",
        "event_id": event_id,
        "event_type": "payment.transaction.created",
        "source": source_id,
        "occurred_at": "2026-11-21T00:00:00Z",
        "received_at": "2026-11-21T00:00:00Z",
        "idempotency_key": str(uuid.uuid4()),
        "payload": {
            "transaction_id": f"txn-{event_id}",
            "amount": "19.95",
            "currency": "USD",
            "status": "succeeded",
        },
    }
    request = urllib.request.Request(
        f"{url.rstrip('/')}/v1/events",
        data=json.dumps(body).encode(),
        headers={
            "Content-Type": "application/json",
            "X-Source-Id": source_id,
            "X-API-Key": api_key,
        },
        method="POST",
    )
    started = time.perf_counter()
    try:
        with urllib.request.urlopen(request, timeout=10) as response:
            return response.status, time.perf_counter() - started
    except urllib.error.HTTPError as error:
        return error.code, time.perf_counter() - started


def main() -> None:
    parser = argparse.ArgumentParser(description="Bounded CloudSentinel ingestion load test")
    parser.add_argument("--url", default="http://127.0.0.1:8000")
    parser.add_argument("--source-id", default="payments-gateway-a")
    parser.add_argument("--api-key", required=True)
    parser.add_argument("--requests", type=int, default=100)
    parser.add_argument("--concurrency", type=int, default=10)
    args = parser.parse_args()

    if not 1 <= args.requests <= 10_000:
        parser.error("--requests must be between 1 and 10000")
    if not 1 <= args.concurrency <= 100:
        parser.error("--concurrency must be between 1 and 100")

    started = time.perf_counter()
    with concurrent.futures.ThreadPoolExecutor(max_workers=args.concurrency) as pool:
        results = list(
            pool.map(
                lambda _: send_request(args.url, args.source_id, args.api_key),
                range(args.requests),
            )
        )
    elapsed = time.perf_counter() - started
    statuses: dict[int, int] = {}
    latencies = [latency for _, latency in results]
    for status, _ in results:
        statuses[status] = statuses.get(status, 0) + 1

    print(json.dumps({
        "requests": args.requests,
        "concurrency": args.concurrency,
        "elapsed_seconds": round(elapsed, 3),
        "requests_per_second": round(args.requests / elapsed, 2),
        "p50_latency_seconds": round(statistics.median(latencies), 3),
        "p95_latency_seconds": round(
            sorted(latencies)[max(0, round(0.95 * len(latencies)) - 1)],
            3,
        ),
        "statuses": dict(sorted(statuses.items())),
    }, indent=2))


if __name__ == "__main__":
    main()
