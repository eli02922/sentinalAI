const environment = dataform.projectConfig.vars.environment;

declare({
  database: dataform.projectConfig.defaultDatabase,
  schema: `${environment}_bronze`,
  name: "raw_events",
});