module "project_apis" {
  source     = "../project-apis"
  project_id = var.project_id
}

module "iam" {
  source      = "../iam"
  project_id  = var.project_id
  name_prefix = var.name_prefix

  depends_on = [module.project_apis]
}

module "networking" {
  source       = "../networking"
  project_id   = var.project_id
  region       = var.region
  name_prefix  = var.name_prefix
  network_cidr = var.network_cidr
  psa_cidr     = var.psa_cidr

  depends_on = [module.project_apis]
}

module "pubsub" {
  source                    = "../pubsub"
  project_id                = var.project_id
  environment               = var.environment
  name_prefix               = var.name_prefix
  publisher_service_account = module.iam.service_account_emails["outbox_publisher"]
  dataflow_service_account  = module.iam.service_account_emails["dataflow_worker"]

  depends_on = [module.project_apis]
}

module "storage" {
  source                   = "../storage"
  project_id               = var.project_id
  environment              = var.environment
  name_prefix              = var.name_prefix
  region                   = var.region
  dataflow_service_account = module.iam.service_account_emails["dataflow_worker"]

  depends_on = [module.project_apis]
}

module "bigquery" {
  source                        = "../bigquery"
  project_id                    = var.project_id
  environment                   = var.environment
  region                        = var.region
  dataset_table_expiration_days = var.dataset_table_expiration_days

  depends_on = [module.project_apis]
}

module "artifact_registry" {
  source      = "../artifact-registry"
  project_id  = var.project_id
  environment = var.environment
  region      = var.region

  depends_on = [module.project_apis]
}

module "cloudsql" {
  source                      = "../cloudsql"
  enabled                     = var.enable_cloud_sql
  project_id                  = var.project_id
  environment                 = var.environment
  region                      = var.region
  network_self_link           = module.networking.network_self_link
  deletion_protection_enabled = var.cloud_sql_deletion_protection_enabled

  depends_on = [module.networking]
}