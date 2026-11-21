function inferConnector(path, side) {
  const value = path.trim().toLowerCase();
  if (value.startsWith("s3://")) return "s3";
  if (value.startsWith("gs://")) return "gcs";
  if (/^(abfss|wasbs|azure):\/\//.test(value)) return "azure_blob";
  if (/^(postgres|postgresql):\/\//.test(value)) return "postgres";
  if (value.startsWith("mysql://")) return "mysql";
  if (value.startsWith("snowflake://")) return "snowflake";
  if (/^https?:\/\//.test(value)) return "api";
  if (side === "destination" && /^[a-z0-9_-]+\.[a-z0-9_-]+\.[a-z0-9_-]+$/.test(value)) {
    return "delta";
  }
  return "unknown";
}

function inferFormat(path) {
  const cleanPath = path.split(/[?#]/, 1)[0].toLowerCase();
  if (cleanPath.endsWith(".csv")) return "csv";
  if (cleanPath.endsWith(".json")) return "json";
  if (cleanPath.endsWith(".parquet")) return "parquet";
  return "unknown";
}

function inferName(sourcePath) {
  const basename = sourcePath.split(/[\\/]/).pop() || "ingestion";
  const name = basename
    .replace(/\.[^.]+$/, "")
    .toLowerCase()
    .replace(/[^a-z0-9]+/g, "_")
    .replace(/^_+|_+$/g, "");
  return `${name || "ingestion"}_demo`.slice(0, 200);
}

export function createMockPlan({ sourcePath, destinationPath, requirements = "" }) {
  const sourceConnector = inferConnector(sourcePath, "source");
  const destinationConnector = inferConnector(destinationPath, "destination");
  const sourceFormat = inferFormat(sourcePath);
  const missingFields = [];
  if (sourceConnector === "unknown") missingFields.push("source_connector");
  if (destinationConnector === "unknown") missingFields.push("destination_connector");
  if (sourceFormat === "unknown") missingFields.push("source_format");

  return {
    pipeline_name: inferName(sourcePath),
    source_connector: sourceConnector,
    destination_connector: destinationConnector,
    source_format: sourceFormat,
    load_mode: /incremental/i.test(requirements) ? "incremental" : "full",
    schedule: /hourly/i.test(requirements) ? "0 * * * *" : "manual",
    steps: [
      "Validate the configured source and destination references.",
      "Simulate source validation; no source data is read.",
      "Simulate destination preparation; no destination data is written.",
    ],
    missing_fields: missingFields,
    warnings: [
      "DEMO MODE: This plan is generated locally and does not contact Databricks or access source or destination data.",
    ],
  };
}
