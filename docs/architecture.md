# CloudSentinel AI Architecture

## 1. Purpose and Scope

CloudSentinel AI is designed for a simulated mid-sized e-commerce and distribution company with 8-12 data sources, 25-50 internal users, a 500,000-event daily scenario, and a 100-event/second peak test. The freshness objective is under five minutes and the pipeline latency objective is p95 under 60 seconds. These are engineering targets to test, not guarantees.

The platform separates operational control data in PostgreSQL from analytical event data in BigQuery. BigQuery remains the canonical Bronze/Silver/Gold warehouse. Snowflake is an optional analytical mirror for cross-platform serving and portfolio demonstrations, fed from a separate GCS export path through Pub/Sub and Snowpipe; it is not a second source of truth. A modular FastAPI application is the control plane; Pub/Sub, Dataflow, BigQuery, and Cloud Storage form the event and analytics plane. Vertex AI may analyze redacted evidence, but only a separately authorized recovery workflow can change processing state.

## 2. Component Responsibilities

| Component | Responsibility | Primary boundary |
| --- | --- | --- |
| FastAPI control plane | Authenticated source ingestion, configuration, incidents, investigation requests, and recovery approvals | Cloud Run; no direct model-controlled infrastructure actions |
| Outbox publisher | Deliver committed ingestion records to Pub/Sub with bounded retry and observable status | PostgreSQL outbox to Pub/Sub |
| Pub/Sub | Buffer and route event types, monitor events, and failed deliveries | At-least-once delivery; consumers must be idempotent |
| Apache Beam on Dataflow | Validate, normalize, enrich, deduplicate within configured state horizons, and route records | Event-time processing with explicit late-data policy |
| BigQuery and Dataform | Bronze raw retention, Silver quality/normalization, Gold business aggregates | Analytical storage; no operational transaction workload |
| Optional Snowflake sink | Load normalized event envelopes from a dedicated GCS prefix using GCS object-finalize notifications and Snowpipe | Secondary analytical mirror; separately enabled and costed |
| Cloud SQL for PostgreSQL | Incidents, source/pipeline configuration, idempotency, outbox, permissions, and recovery/audit metadata | Operational state only |
| Vertex AI investigator | Produce schema-validated, evidence-grounded hypotheses and recommendations | Receives minimized evidence; no credentials, secrets, or direct execution tools |
| Cloud Workflows | Execute bounded, approved recovery steps and wait for verification | Explicit approval, retry ceiling, batch ceiling, timeout, and audit trail |
| React dashboard | Display backend-derived operations and data quality; request investigation and submit authorized approval | No credentials or sensitive raw event payloads in the browser |

Keep the API as a modular monolith until independent scaling, ownership, or security boundaries justify splitting it. The Dataflow worker and recovery workflow remain separate execution identities.

## 3. Data Flow

```mermaid
flowchart LR
    Sources[Commerce, payments, inventory, shipping, ERP] --> API[FastAPI on Cloud Run]
    API -->|Validate, authenticate, persist idempotency + outbox| SQL[(Cloud SQL PostgreSQL)]
    SQL --> Publisher[Outbox publisher]
    Publisher --> Topics[Pub/Sub event topics]
    Topics --> Beam[Apache Beam on Dataflow]
    Beam -->|Accepted raw events| Bronze[(BigQuery Bronze)]
    Beam -->|Optional normalized JSON files| SnowflakeGCS[(Dedicated GCS export prefix)]
    SnowflakeGCS -->|OBJECT_FINALIZE notifications| SnowflakeTopic[Dedicated Pub/Sub topic and pull subscription]
    SnowflakeTopic --> Snowpipe[Snowpipe auto-ingest]
    Snowpipe --> Snowflake[(Snowflake VARIANT landing mirror)]
    Beam -->|Invalid records| Quarantine[(Cloud Storage quarantine)]
    Beam -->|Processing failures| DLQ[Dead-letter topic]
    Bronze --> Transform[Dataform incremental transforms]
    Transform --> Silver[(BigQuery Silver)]
    Silver --> Gold[(BigQuery Gold)]
    Topics --> Monitor[Pipeline metrics and Cloud Monitoring]
    Beam --> Monitor
    Monitor --> Incident[Incident records in PostgreSQL]
    Dashboard[React operations dashboard] <--> API
    Incident --> Investigator[Vertex AI investigator]
    Investigator -->|Validated hypotheses and actions| API
    API -->|Authorized, bounded request| Workflow[Cloud Workflows]
    Workflow -->|Replay / retry / verify| DLQ
    Workflow --> SQL
    Workflow --> Monitor
```

The HTTP ingestion contract uses a transactional outbox: the API acknowledges an event only after the event and its idempotency/outbox records commit together. A publisher retries pending records and marks them sent only after Pub/Sub acknowledges publication. Duplicate publications remain possible and are handled downstream. API-key authentication is the initial source integration; OAuth can be added for user-facing access without changing the event envelope.

Pub/Sub and Dataflow are treated as at-least-once systems. A Pub/Sub subscription dead-letter policy handles delivery failures; it is not the malformed-record path. Beam validation failures are explicitly written to quarantine and the dead-letter topic with a reason code and event reference. Dataflow retries and duplicate delivery are bounded, observable, and safe to replay. Silver transformations deduplicate by stable `event_id` and apply business-key checks; Bronze remains an auditable raw record of accepted input.

The initial Beam package targets SDK 2.76 and validates the v1 envelope plus registered order, payment, inventory, and shipping payload schemas. Valid events use 60-second event-time windows, a 24-hour allowed-lateness horizon, and `(source, event_id)` deduplication within each window. Events older than the horizon are written to quarantine and the dead-letter topic for controlled backfill. Bronze writes partition on `received_at` and cluster on `event_type` and `source`.

The optional Snowflake path is isolated from the core event topics: Dataflow writes normalized JSON files under `events/` in its dedicated landing bucket, GCS emits only `OBJECT_FINALIZE` notifications to a Snowflake-only pull subscription, and Snowpipe loads each file into a `VARIANT` landing table. The Pub/Sub subscription is never shared with another consumer. Storage and notification integrations use different Snowflake-generated service accounts with separate least-privilege GCP grants. BigQuery remains canonical; Snowflake ingestion status and reconciliation are a later application milestone.

## 4. GCP Service Mapping

| Service | Use |
| --- | --- |
| Cloud Run | FastAPI control plane and outbox publisher, with explicit maximum instances and separate service accounts |
| Cloud Pub/Sub | Domain event topics (`orders-events`, `payments-events`, `inventory-events`, `shipping-events`), pipeline monitoring, and dead-letter routing |
| Dataflow / Apache Beam | Streaming validation, normalization, enrichment, event-time windows, metrics, and output routing |
| BigQuery | Bronze, Silver, and Gold datasets with partitioning and clustering based on query patterns |
| Snowflake (optional) | Secondary analytical mirror using Snowflake storage/notification integrations and Snowpipe; does not replace BigQuery or Cloud SQL |
| Dataform | Versioned, incremental SQL transformations and warehouse data-quality assertions |
| Cloud SQL PostgreSQL | Transactional operational state, managed backups, and point-in-time recovery configuration |
| Cloud Storage | Dataflow temporary/staging objects, quarantined records, exports, and versioned recovery artifacts with lifecycle rules |
| Cloud Workflows | Approval-gated recovery orchestration with bounded retries, timeouts, and verification |
| Vertex AI | Structured incident investigation using approved, minimized evidence and runbooks |
| Artifact Registry | Versioned API and worker images with vulnerability scanning |
| Secret Manager | Runtime secrets and sensitive configuration; no checked-in credentials |
| Cloud Monitoring, Logging, Trace, Error Reporting | Metrics, structured logs, trace correlation, alerting, and service error visibility |
| Cloud Load Balancing / Cloud Armor | Optional public edge controls when the deployed exposure model requires them; not assumed for local development |

## 5. Event and Storage Contracts

### Event envelope

All source adapters normalize requests to a versioned envelope. The payload is event-type-specific and validated against a versioned JSON Schema before enqueueing.

```json
{
  "event_id": "stable-source-event-id",
  "event_type": "payment.transaction.created",
  "schema_version": 1,
  "source": "payments-gateway-a",
  "occurred_at": "2026-11-05T12:00:00Z",
  "received_at": "2026-11-05T12:00:01Z",
  "correlation_id": "request-correlation-id",
  "idempotency_key": "source-scoped-key",
  "payload": {
    "transaction_id": "txn-123",
    "order_id": "order-456",
    "amount": "19.95",
    "currency": "USD",
    "status": "succeeded"
  }
}
```

Amounts are represented as decimal strings at the boundary, then normalized to a fixed-precision numeric type. Timestamps are timezone-aware UTC instants. Schema evolution is additive by default; incompatible changes require a new schema version and a staged consumer rollout. Sensitive fields are excluded or tokenized before warehouse persistence and are never forwarded to the model unless explicitly approved and necessary.

### Operational PostgreSQL model

Initial tables are `data_sources`, `pipeline_configs`, `incidents`, `recovery_executions`, `app_users`, `role_bindings`, `idempotency_records`, `outbox_events`, and `audit_records`. Use UUID primary keys, UTC timestamps, constrained status/severity values, and JSONB only for bounded evidence/configuration documents. Add unique constraints on `(source_id, idempotency_key)` and `(pipeline_id, config_version)`. Index incident status/severity and creation time, outbox delivery state and creation time, and recovery execution by incident/time. Audit records are append-only at the application layer and exported to a separately controlled log sink; the database alone is not represented as immutable storage.

### BigQuery medallion model

| Layer | Initial shape | Retention and access intent |
| --- | --- | --- |
| Bronze | `raw_events`: event envelope fields, `payload` and `normalized` JSON, source metadata, and receipt/event timestamps written by Beam | Partition by `received_at`; cluster by event type/source; restricted raw access |
| Silver | Incremental `payments`, `orders`, `inventory_changes`, and `shipping_updates` with typed business fields and stable `(source, event_id)` keys | Partition by receipt date; 14-day merge lookback and source/event deduplication |
| Gold | Incremental daily revenue, payment success rate, inventory adjustments, and shipment-status aggregates | Partition by event date; aggregate access for dashboard users |

Dataform declares the Beam-written Bronze table, casts JSON fields into typed Silver tables, and builds Gold business summaries. Environment-scoped assertions cover Bronze envelope columns, Silver key uniqueness and domain constraints, and Gold aggregate validity. Incremental source and target filters use a 14-day lookback, which exceeds the Beam 24-hour lateness horizon. Replays older than that require a larger lookback or a reviewed full refresh. Dataform compilation is verified locally; assertions and model queries still need execution against a provisioned BigQuery project.

## 6. AI Investigation and Recovery Safety

The investigator input consists of incident type, pipeline/source identifiers, bounded error summaries, processing metrics, failed-record counts, recent execution history, and approved runbook excerpts. The API redacts secrets and unnecessary payload fields before model invocation. The model response is parsed against a Pydantic schema with severity enum, non-negative affected-record count, separate observed facts and hypotheses, recommended actions, recovery steps, and `requires_human_approval`.

An AI hypothesis is not persisted or presented as a verified root cause without supporting evidence. The UI shows evidence and model suggestions distinctly. The model has no GCP credentials, tool access, or ability to launch a workflow. Recovery requires an authenticated user with the recovery-approver role, an explicit approval record, and a server-side policy check. Workflows enforce an allowlisted action, maximum retry count, maximum batch size, exponential backoff, timeout, audit metadata, and post-recovery record-count/data-quality verification. A recovery is successful only after that verification passes.

## 7. Infrastructure, Environments, and Delivery

Terraform uses reusable modules for project APIs, IAM/service identities, networking, Artifact Registry, Pub/Sub, Cloud Storage, BigQuery, Cloud SQL, Cloud Run, Dataflow, Workflows, Secret Manager, and monitoring/alerting. The initial implementation includes project APIs, workload identities, networking/private service access, Pub/Sub and bounded DLQ routing, quarantine/staging buckets, medallion datasets, Artifact Registry, state bootstrap, and an opt-in Cloud SQL database. A separate `snowflake` root provisions the optional GCS/Pub/Sub/Snowpipe mirror and requires its own state prefix and Snowflake authentication. Cloud Run, Dataflow jobs, Workflows, Secret Manager values, and monitoring/budget policies remain planned until their service contracts, billing details, and alert thresholds are available. Environment roots are separate for `dev` and `staging`, with shared module versions, project/region variables, required labels, and least-privilege service identities for ingestion, processing, AI, and recovery. No application identity receives Owner or Editor.

The remote-state bucket is bootstrapped separately, versioned, and access-restricted; see [Terraform setup and deployment steps](../infrastructure/terraform/README.md) for local-state migration and isolated backend prefixes. Terraform plans are reviewed before apply. GitHub Actions uses Workload Identity Federation and short-lived credentials; service-account JSON keys are prohibited. The deploy workflow builds and scans immutable images, deploys to Cloud Run, updates Dataflow artifacts, runs smoke checks, and retains the prior revision for rollback. Costly production resources are documented but not continuously provisioned by default. The current provider is pinned to Google provider `8.10.0` based on official Registry release metadata checked on 2026-11-05; the configurations were validated with Terraform `1.17.1`.

Runtime baseline: Python 3.12+ for the API, Python 3.12-3.14 for the Beam 2.76/Dataflow worker, and Node.js 22 LTS for the planned frontend. API dependencies are pinned in the root `pyproject.toml`/`uv.lock`; worker dependencies are pinned in `data-pipeline/pyproject.toml`/`data-pipeline/uv.lock`. The API tests pass on Python 3.14. Python 3.14 is available, but Beam DirectRunner execution and Dataflow compatibility have not been verified here. Terraform provider versions are pinned in their lockfiles.

## 8. Security Architecture

- Separate service accounts and IAM roles for API ingestion, outbox publication, Dataflow, investigation, and recovery.
- Authenticate sources at the API boundary, validate authorization and role bindings for operator actions, and enforce shared source-scoped rate limits in PostgreSQL (SQLite locally).
- Store secrets only in Secret Manager; use TLS for service traffic and platform-managed encryption at rest. Apply CMEK only when a defined compliance need justifies its operational cost.
- Snowflake provider keypair credentials are injected through `SNOWFLAKE_PRIVATE_KEY` and other Snowflake environment variables; never place key material in `.tfvars`, provider HCL, CI logs, or Terraform plans. GCS and Pub/Sub grants target Snowflake's distinct integration service accounts.
- Keep Cloud SQL private where practical; restrict ingress and egress by service identity/network policy. Do not expose database, Pub/Sub, or raw BigQuery access to the browser.
- Minimize event data in logs, traces, incidents, and AI prompts. Correlate with IDs rather than copying full payloads.
- Enable audit logs, container/dependency scanning, and secret/dependency checks in CI. Treat Terraform state and generated plans as sensitive artifacts.
- Define retention and deletion policies for raw events, quarantine, AI evidence, audit data, and backups before production onboarding.

## 9. Reliability Objectives and Disaster Recovery Targets

Initial SLOs to measure are API availability 99.9%, event processing p95 under 60 seconds, data freshness under five minutes, and incident detection under two minutes. Recovery verification target is under ten minutes. Each objective needs a defined measurement window, denominator, exclusions, and dashboard before it can be reported as met. Alerts cover Pub/Sub backlog, Dataflow failure/latency, freshness, Cloud Run errors, dead-letter growth, and Cloud SQL health.

Provisional recovery objectives for design and test planning are: warehouse RPO 15 minutes; operational database RPO one hour; single-service/regional component RTO four hours; regional disruption RTO eight hours. These are targets, not tested guarantees. Proposed controls include Cloud SQL automated backups/PITR, BigQuery time travel and controlled exports, versioned Cloud Storage objects, retained Pub/Sub messages where configured, reproducible secondary-region Terraform, and Cloud Run revision rollback. A recovery scenario is not considered supported until a failure is injected, restoration is executed, integrity is checked, and elapsed recovery time is recorded.

Required exercises: failed Cloud Run rollout and rollback; Dataflow job failure and restart; Pub/Sub backlog drain; malformed schema/quarantine and corrected replay; accidental warehouse deletion recovery; Cloud SQL restore; and regional failover. Each runbook must state prerequisites, RPO/RTO measurement, validation queries, and known limitations.

## 10. Cost Assumptions and Controls

No defensible monthly dollar estimate is published at Milestone 1: project region, retention, query volume, Dataflow mode/worker sizing, Cloud SQL availability tier, and test duration have not been selected, and no GCP billing data is available. Milestone 2 must produce a dated estimate from the official pricing calculator for development and staging before apply, plus a metered load-test report. Budget alerts notify; they do not cap or automatically stop spending.

Primary cost drivers are Dataflow worker-hours, Cloud SQL compute/storage/backups, BigQuery scanned bytes and storage, Pub/Sub throughput/retention, Cloud Logging/Monitoring ingestion and retention, Cloud Storage retention, optional Snowpipe serverless ingestion and Snowflake storage/query compute, Vertex AI tokens, and load-test duration. Snowpipe itself does not require a virtual warehouse, but analytical queries against Snowflake do. Development defaults should scale Cloud Run to zero/low maximum instances, use bounded Dataflow workers and short jobs where practical, partition/cluster BigQuery tables, enforce query byte limits, apply storage lifecycle rules, and tear down nonessential resources. Staging should be provisioned only for integration, reliability, and load tests. Always-on production redundancy, private networking/NAT, CMEK, long retention, and high-volume AI investigations incur additional cost and require explicit review.

## 11. Terraform Module Design

| Module | Owns | Important inputs/outputs |
| --- | --- | --- |
| `project-apis` | Required API enablement | Project ID; enabled service list |
| `iam` | Dedicated service accounts and narrowly scoped bindings | Project, environment; service account emails |
| `networking` | VPC/subnets/private service access and egress controls | Region/CIDRs; network and subnet IDs |
| `artifact-registry` | Image repositories and scanning configuration | Repository names; repository URLs |
| `pubsub` | Domain/monitoring/DLQ topics, subscriptions, retry and dead-letter policy | Topic names, retention/retry limits; topic/subscription IDs |
| `storage` | Staging, quarantine, export buckets and lifecycle/versioning | Region, retention; bucket names |
| `bigquery` | Datasets, raw tables, access boundaries | Dataset locations; dataset IDs |
| `cloudsql` | PostgreSQL instance, database, private connectivity and backups | Tier, network, backup policy; connection name |
| `cloudrun` | API/publisher services and runtime configuration | Image, identity, scaling limits; service URLs |
| `dataflow` | Job/service identity, staging references, worker caps | Image/template, region, worker limits |
| `workflows` | Recovery orchestration and service identity | Workflow source, allowed endpoints; workflow ID |
| `monitoring` | Dashboards, SLO metrics, alert policies | Thresholds, notification channels; dashboard/policy IDs |
| `secret-manager` | Secret containers and IAM access, not secret values | Secret IDs, accessor identities |

Modules must expose only necessary outputs and avoid embedding secret values in state. Environment configuration supplies project, region, labels, quotas, budget context, and lower cost limits for development. State-bucket creation is a separate bootstrap operation.

## 12. Milestones and Initial Backlog

| Milestone | Scope | Exit evidence |
| --- | --- | --- |
| 1. Architecture and foundation | This document, repository conventions, component boundaries, data/security/cost design | Architecture reviewed; unresolved assumptions listed; no unverified implementation claims |
| 2. Terraform and GCP foundation | Dev/staging modules, state bootstrap, identities, Pub/Sub, storage, warehouse, database, budgets/alerts | `terraform fmt`/validate/plan and least-privilege review; cost estimate before apply |
| 3. API and ingestion | FastAPI contracts/auth/rate limits, idempotency/outbox, Pub/Sub publisher | Implemented; 18 local SQLite/fake-publisher tests pass. Live Pub/Sub integration remains |
| 4. Beam/Dataflow | Validation, normalization, event-time handling, quarantine, DLQ, metrics | Beam 2.76 package and DirectRunner tests added; schema tests pass. DirectRunner/Dataflow smoke and replay verification remain |
| 5. BigQuery/Dataform | Bronze declaration, typed Silver, Gold aggregates, incremental assertions | Implemented; 13 actions compile for dev and staging. BigQuery assertions, runtime queries, and bounded backfill remain |
| 6. Investigation/recovery | Vertex AI structured investigation and approval-gated Workflows | Local incident/investigation/recovery API, role checks, evidence redaction, bounded allowlist, and approval audit are implemented. Vertex AI and Workflow adapters, managed execution, and replay verification remain |
| 7. Dashboard/security/monitoring | Backend-backed operational views, roles, SLOs, alerting | Frontend tests, API integration, responsive browser verification, alert exercise |
| 8. CI/CD and operational proof | WIF pipelines, load/failure tests, DR/cost docs, demo | CI gates and a deployment template, bounded load tooling, operational/DR evidence templates, and reproducible demo instructions are implemented. Live load/failure/restore evidence remains |

Initial implementation backlog, in dependency order:

1. Establish Python/Node toolchain and dependency lockfiles against supported managed runtimes. (API Python dependencies are pinned and locked; Beam/frontend remain.)
2. Define event JSON Schemas, domain event examples, and compatibility tests.
3. Implement API authentication, validation, source-scoped idempotency, transactional outbox, and publisher observability.
4. Provision the least-privilege development foundation and local test substitutes.
5. Add Beam transforms and contract-driven validation before enabling managed streaming jobs. (Implementation is present; DirectRunner/replay smoke remains.)
6. Execute BigQuery/Dataform assertions and a bounded backfill against a provisioned dev project. Local incident and approval-gated recovery APIs are implemented; add the Vertex AI and Cloud Workflows adapters and verify bounded replay before claiming managed recovery.
7. Integrate AI only after evidence redaction, response schema, and authorization tests exist.
8. Build the dashboard from API contracts, then add deployment, load, cost, and disaster-recovery evidence.

## 13. Decisions and Open Constraints

- The API acknowledges after durable database/outbox commit, not after synchronous Pub/Sub publication; this avoids a database/Pub/Sub dual-write loss window.
- Pub/Sub and streaming writes are at-least-once. Deduplication is explicit and layered; no exactly-once end-to-end claim is made.
- Invalid records and subscription delivery failures are separate operational paths with separate metrics and recovery procedures.
- BigQuery is the analytical source of truth; Cloud SQL is not used for reporting-scale event storage.
- No region, data residency requirement, identity provider, retention period, production budget, or notification channel has been specified. These are required inputs before production Terraform or cost commitments.
- GCP service API/provider compatibility and model availability must be checked against current official documentation at implementation time. They have not been verified in Milestone 1.