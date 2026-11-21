export function formatCount(value) {
  return typeof value === "number" ? value.toLocaleString() : "0";
}

export function createEventEnvelope({ source, eventType, payload, now = new Date(), createId = () => crypto.randomUUID() }) {
  return {
    event_id: createId(),
    event_type: eventType,
    schema_version: 1,
    source,
    occurred_at: now.toISOString(),
    idempotency_key: createId(),
    payload,
  };
}

export function renderOperationsSummary(summary) {
  const incidentCount = Object.values(summary.incidents || {}).reduce(
    (total, count) => total + count,
    0,
  );
  const recoveryCount = Object.values(summary.recovery_executions || {}).reduce(
    (total, count) => total + count,
    0,
  );
  return [
    ["Incidents", incidentCount],
    ["Investigations", summary.investigations || 0],
    ["Recovery requests", recoveryCount],
    ["Audit records", summary.audit_records || 0],
  ];
}

if (typeof document !== "undefined") {
  const apiUrl = document.querySelector("#api-url");
  const operatorId = document.querySelector("#operator-id");
  const operatorKey = document.querySelector("#operator-key");
  const status = document.querySelector("#status");
  const cards = document.querySelector("#summary-cards");
  const incidents = document.querySelector("#incident-list");
  const ingestionForm = document.querySelector("#ingestion-form");
  const ingestionStatus = document.querySelector("#ingestion-status");

  async function apiRequest(path) {
    const response = await fetch(`${apiUrl.value.replace(/\/$/, "")}${path}`, {
      headers: {
        "X-Operator-Id": operatorId.value,
        "X-Operator-Key": operatorKey.value,
      },
    });
    if (!response.ok) {
      throw new Error(`${response.status} ${response.statusText}`);
    }
    return response.json();
  }

  document.querySelector("#load").addEventListener("click", async () => {
    cards.replaceChildren();
    incidents.replaceChildren();
    status.textContent = "Loading...";
    try {
      const [summary, incidentRows] = await Promise.all([
        apiRequest("/v1/operations/summary"),
        apiRequest("/v1/incidents?limit=25"),
      ]);
      renderOperationsSummary(summary).forEach(([label, value]) => {
        const card = document.createElement("article");
        card.className = "card";
        card.innerHTML = `<span>${label}</span><strong>${formatCount(value)}</strong>`;
        cards.append(card);
      });
      incidentRows.forEach((incident) => {
        const row = document.createElement("article");
        row.className = "incident";
        row.innerHTML =
          `<div><strong>${escapeHtml(incident.summary)}</strong><small>${escapeHtml(incident.incident_type)} · ${escapeHtml(incident.pipeline_id || "no pipeline")}</small></div>` +
          `<span class="severity ${escapeHtml(incident.severity)}">${escapeHtml(incident.severity)}</span>`;
        incidents.append(row);
      });
      status.textContent = `Loaded ${incidentRows.length} incidents`;
    } catch (error) {
      status.textContent = `Unable to load operations data: ${error.message}`;
    }
  });

  ingestionForm.addEventListener("submit", async (event) => {
    event.preventDefault();
    const submitButton = document.querySelector("#submit-event");
    const source = document.querySelector("#source-id").value.trim();
    const sourceKey = document.querySelector("#source-key").value;
    const eventType = document.querySelector("#event-type").value.trim();
    let payload;
    try {
      payload = JSON.parse(document.querySelector("#event-payload").value);
    } catch (error) {
      ingestionStatus.textContent = `Payload must be valid JSON: ${error.message}`;
      return;
    }
    if (payload === null || Array.isArray(payload) || typeof payload !== "object") {
      ingestionStatus.textContent = "Payload must be a JSON object.";
      return;
    }

    submitButton.disabled = true;
    ingestionStatus.textContent = "Submitting event...";
    try {
      const response = await fetch(`${apiUrl.value.replace(/\/$/, "")}/v1/events`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          "X-Source-Id": source,
          "X-API-Key": sourceKey,
        },
        body: JSON.stringify(createEventEnvelope({ source, eventType, payload })),
      });
      const responseText = await response.text();
      let result;
      try {
        result = JSON.parse(responseText);
      } catch {
        result = { detail: responseText || response.statusText };
      }
      if (!response.ok) {
        const detail = Array.isArray(result.detail)
          ? result.detail.map((issue) => `${issue.loc?.join(".") || "request"}: ${issue.msg}`).join("; ")
          : result.detail || `${response.status} ${response.statusText}`;
        throw new Error(detail);
      }
      ingestionStatus.textContent = result.duplicate
        ? `Duplicate retry: ${result.event_id} was already accepted.`
        : `Accepted: ${result.event_id}. The outbox publisher must deliver it downstream.`;
    } catch (error) {
      ingestionStatus.textContent = `Ingestion failed: ${error.message}`;
    } finally {
      submitButton.disabled = false;
    }
  });
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}
