export function formatCount(value) {
  return typeof value === "number" ? value.toLocaleString() : "0";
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
}

function escapeHtml(value) {
  return String(value)
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;")
    .replaceAll("'", "&#039;");
}
