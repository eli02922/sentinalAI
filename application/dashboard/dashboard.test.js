import test from "node:test";
import assert from "node:assert/strict";
import { createEventEnvelope, formatCount, renderOperationsSummary } from "./dashboard.js";

test("formats summary counts", () => {
  assert.equal(formatCount(1250), "1,250");
  assert.equal(formatCount(undefined), "0");
});

test("renders dashboard totals", () => {
  const result = renderOperationsSummary({
    incidents: { open: 2, investigating: 1, resolved: 3 },
    investigations: 4,
    recovery_executions: { pending_approval: 1, completed: 2 },
    audit_records: 9,
  });

  assert.deepEqual(result, [
    ["Incidents", 6],
    ["Investigations", 4],
    ["Recovery requests", 3],
    ["Audit records", 9],
  ]);
});

test("builds an ingestion envelope with matching source and generated identifiers", () => {
  let id = 0;
  const envelope = createEventEnvelope({
    source: "payments-gateway-a",
    eventType: "payment.transaction.created",
    payload: { transaction_id: "txn-1" },
    now: new Date("2026-11-21T01:00:00.000Z"),
    createId: () => `id-${++id}`,
  });

  assert.deepEqual(envelope, {
    event_id: "id-1",
    event_type: "payment.transaction.created",
    schema_version: 1,
    source: "payments-gateway-a",
    occurred_at: "2026-11-21T01:00:00.000Z",
    idempotency_key: "id-2",
    payload: { transaction_id: "txn-1" },
  });
});
