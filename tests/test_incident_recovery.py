from cloudsentinel_api.config import Settings
from cloudsentinel_api.database import initialize_database
from cloudsentinel_api.main import create_app
from cloudsentinel_api.models import AuditRecord, Incident, RecoveryExecution
from fastapi.testclient import TestClient
from pydantic import SecretStr
from sqlalchemy import create_engine, func, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

OPERATOR_KEYS = {
    "requester": SecretStr("requester-local-key"),
    "investigator": SecretStr("investigator-local-key"),
    "approver": SecretStr("approver-local-key"),
}
OPERATOR_ROLES = {
    "requester": ["incident-manager"],
    "investigator": ["investigator"],
    "approver": ["recovery-approver"],
}


def create_client() -> tuple[TestClient, Session]:
    engine = create_engine(
        "sqlite://",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
    )
    initialize_database(engine)
    client = TestClient(
        create_app(Settings(operator_api_keys=OPERATOR_KEYS, operator_roles=OPERATOR_ROLES), engine)
    )
    return client, Session(engine)


def headers(operator_id: str) -> dict[str, str]:
    return {"X-Operator-Id": operator_id, "X-Operator-Key": OPERATOR_KEYS[operator_id].get_secret_value()}


def create_incident(client: TestClient) -> dict[str, object]:
    response = client.post(
        "/v1/incidents",
        headers=headers("requester"),
        json={
            "incident_type": "pipeline.failure",
            "severity": "high",
            "pipeline_id": "orders-stream",
            "summary": "The orders stream has stopped processing.",
            "evidence": {"error": "worker timeout", "api_key": "should-not-persist", "nested": {"email": "x@example.com"}},
        },
    )
    assert response.status_code == 201
    return response.json()


def create_investigation(client: TestClient, incident_id: str) -> dict[str, object]:
    response = client.post(
        f"/v1/incidents/{incident_id}/investigations",
        headers=headers("investigator"),
        json={
            "observed_facts": ["The worker heartbeat stopped."],
            "hypotheses": ["A transient worker failure may have occurred."],
            "recommended_actions": ["Review the failed job before replay."],
            "recovery_steps": ["Replay a bounded dead-letter batch."],
            "affected_record_count": 12,
            "requires_human_approval": True,
        },
    )
    assert response.status_code == 201
    return response.json()


def create_recovery_request(
    client: TestClient,
    incident: dict[str, object] | None = None,
    investigation: dict[str, object] | None = None,
) -> dict[str, object]:
    incident = incident or create_incident(client)
    investigation = investigation or create_investigation(client, incident["id"])
    response = client.post(
        f"/v1/incidents/{incident['id']}/recovery-requests",
        headers=headers("requester"),
        json={
            "investigation_id": investigation["id"],
            "action": "replay_dead_letter",
            "rationale": "Replay the confirmed failed records after validation.",
            "max_attempts": 3,
            "batch_size": 100,
        },
    )
    assert response.status_code == 201
    return response.json()


def test_incident_evidence_is_redacted_and_roles_are_required() -> None:
    client, session = create_client()
    denied = client.post(
        "/v1/incidents",
        headers=headers("investigator"),
        json={"incident_type": "pipeline.failure", "severity": "high", "summary": "Stopped"},
    )
    incident = create_incident(client)

    assert denied.status_code == 403
    assert incident["evidence"]["api_key"] == "[REDACTED]"
    assert incident["evidence"]["nested"]["email"] == "[REDACTED]"
    assert session.scalar(select(Incident)).evidence["api_key"] == "[REDACTED]"


def test_recovery_requires_distinct_approver_and_is_one_time() -> None:
    client, session = create_client()
    recovery = create_recovery_request(client)
    self_approval = client.post(
        f"/v1/recovery-executions/{recovery['id']}/decision",
        headers={"X-Operator-Id": "requester", "X-Operator-Key": "requester-local-key"},
        json={"decision": "approve", "note": "self approval"},
    )
    approval = client.post(
        f"/v1/recovery-executions/{recovery['id']}/decision",
        headers=headers("approver"),
        json={"decision": "approve", "note": "Reviewed and bounded."},
    )
    second_decision = client.post(
        f"/v1/recovery-executions/{recovery['id']}/decision",
        headers=headers("approver"),
        json={"decision": "reject"},
    )

    assert recovery["status"] == "pending_approval"
    assert self_approval.status_code == 403
    assert approval.status_code == 200
    assert approval.json()["status"] == "approved"
    assert approval.json()["approved_by"] == "approver"
    assert second_decision.status_code == 409
    assert session.scalar(select(func.count()).select_from(RecoveryExecution)) == 1
    assert session.scalar(select(func.count()).select_from(AuditRecord)) == 4


def test_recovery_actions_and_bounds_are_validated() -> None:
    client, session = create_client()
    incident = create_incident(client)
    investigation = create_investigation(client, incident["id"])
    invalid = client.post(
        f"/v1/incidents/{incident['id']}/recovery-requests",
        headers=headers("requester"),
        json={
            "investigation_id": investigation["id"],
            "action": "delete_warehouse",
            "rationale": "Not an allowlisted action.",
            "max_attempts": 20,
            "batch_size": 100_000,
        },
    )

    assert invalid.status_code == 422
    assert session.scalar(select(func.count()).select_from(RecoveryExecution)) == 0


def test_operations_dashboard_reads_are_authenticated_and_include_related_records() -> None:
    client, _ = create_client()

    incident = create_incident(client)
    investigation = create_investigation(client, incident["id"])
    recovery = create_recovery_request(client, incident, investigation)

    missing_auth = client.get("/v1/incidents")
    listed = client.get("/v1/incidents", headers=headers("investigator"))
    detail = client.get(f"/v1/incidents/{incident['id']}", headers=headers("approver"))
    summary = client.get("/v1/operations/summary", headers=headers("requester"))
    audit = client.get(
        "/v1/audit-records",
        headers=headers("investigator"),
        params={"target_id": incident["id"]},
    )

    assert missing_auth.status_code == 401
    assert listed.status_code == 200
    assert listed.json()[0]["id"] == incident["id"]
    assert detail.status_code == 200
    assert detail.json()["investigations"][0]["id"] == investigation["id"]
    assert detail.json()["recovery_executions"][0]["id"] == recovery["id"]
    assert summary.status_code == 200
    assert summary.json()["incidents"]["investigating"] == 1
    assert summary.json()["investigations"] == 1
    assert summary.json()["recovery_executions"]["pending_approval"] == 1
    assert audit.status_code == 200
    assert audit.json()