terraform {
  required_version = ">= 1.7.0"

  required_providers {
    google = {
      source  = "hashicorp/google"
      version = ">= 5.11.0"
    }
    null = {
      source  = "hashicorp/null"
      version = ">= 3.0"
    }
    random = {
      source  = "hashicorp/random"
      version = ">= 3.0"
    }
  }
}

provider "google" {
  project               = var.project_id
  region                = var.region
  user_project_override = var.user_project_override
  billing_project       = var.billing_project_id != null ? var.billing_project_id : var.project_id
}

provider "google-beta" {
  project               = var.project_id
  region                = var.region
  user_project_override = var.user_project_override
  billing_project       = var.billing_project_id != null ? var.billing_project_id : var.project_id
}

locals {
  # Base APIs always required by DCP core
  base_apis = [
    "apikeys.googleapis.com",
    "maps-backend.googleapis.com",
    "places-backend.googleapis.com",
    "run.googleapis.com",
    "iam.googleapis.com",
    "cloudresourcemanager.googleapis.com",
    "secretmanager.googleapis.com",
    "artifactregistry.googleapis.com",
  ]

  # Conditional APIs based on enabled modules and features
  compute_apis = (var.enable_network || var.enable_load_balancer || var.enable_redis || var.enable_ingestion) ? ["compute.googleapis.com"] : []
  redis_apis   = var.enable_redis ? ["redis.googleapis.com"] : []
  spanner_apis = var.enable_spanner ? ["spanner.googleapis.com"] : []

  ingestion_apis = var.enable_ingestion ? [
    "workflows.googleapis.com",
    "workflowexecutions.googleapis.com",
    "dataflow.googleapis.com",
    "batch.googleapis.com",
    "monitoring.googleapis.com",
    "cloudscheduler.googleapis.com",
  ] : []

  bigquery_apis = var.spanner_enable_bigquery_connection ? [
    "bigqueryconnection.googleapis.com",
    "bigquery.googleapis.com",
    "bigqueryreservation.googleapis.com",
  ] : []

  aiplatform_apis = var.spanner_enable_embeddings_generation ? ["aiplatform.googleapis.com"] : []

  # Combined unique set of APIs to enable
  required_apis = toset(flatten([
    local.base_apis,
    local.compute_apis,
    local.redis_apis,
    local.spanner_apis,
    local.ingestion_apis,
    local.bigquery_apis,
    local.aiplatform_apis,
  ]))
}

resource "google_project_service" "apis" {
  for_each = local.required_apis

  service            = each.key
  disable_on_destroy = false
}

locals {
  # Redirect abandoned 'latest' alias to 'stable' for Dataflow templates
  df_template_version = var.dcp_version == "latest" ? "stable" : var.dcp_version

  global_config = {
    project_id                    = var.project_id
    region                        = var.region
    instance_name                 = var.instance_name != "" ? var.instance_name : var.namespace
    stateful_deletion_protection  = var.stateful_deletion_protection
    stateless_deletion_protection = var.stateless_deletion_protection
    skip_container_restarts       = var.skip_container_restarts
  }

  spanner_config = {
    enable                             = var.enable_spanner
    create_instance                    = var.spanner_create_instance
    create_db                          = var.spanner_create_database
    instance_id                        = var.spanner_instance_id
    database_id                        = var.spanner_database_id
    version_retention_period           = var.spanner_version_retention_period
    processing_units                   = var.spanner_processing_units
    enable_bigquery_connection         = var.spanner_enable_bigquery_connection
    enable_embeddings_generation       = var.spanner_enable_embeddings_generation
    bigquery_connection_name           = var.spanner_bigquery_connection_name
    create_bigquery_reservation        = var.spanner_create_bigquery_reservation
    bigquery_reservation_slot_capacity = var.spanner_bigquery_reservation_slot_capacity
    bigquery_reservation_max_slots     = var.spanner_bigquery_reservation_max_slots
  }

  datacommons_services_config = {
    enable                            = var.enable_datacommons_services
    image                             = coalesce(var.datacommons_services_image, "gcr.io/datcom-ci/datacommons-services:${var.dcp_version}")
    name                              = var.datacommons_services_name
    min_instances                     = var.datacommons_services_min_instances
    max_instances                     = var.datacommons_services_max_instances
    cpu                               = var.datacommons_services_cpu
    memory                            = var.datacommons_services_memory
    google_analytics_tag              = var.datacommons_services_google_analytics_tag_id
    search_scope                      = var.datacommons_services_mcp_search_scope
    instructions_path                 = var.datacommons_services_mcp_instructions_path != null ? trimsuffix(var.datacommons_services_mcp_instructions_path, "/") : null
    allow_unauthenticated_access      = var.datacommons_services_allow_unauthenticated_access
    restrict_ingress_to_load_balancer = var.datacommons_services_restrict_ingress_to_load_balancer
    website_disable_google_maps_api   = var.datacommons_services_website_disable_google_maps_api
    website_search_scope              = var.datacommons_services_website_search_scope
  }

  network_config = {
    enable                    = var.enable_network
    enable_workload_vpc       = var.enable_workload_vpc
    prune_cloud_run_revisions = var.network_prune_cloud_run_revisions
    create_vpc                = var.network_create_vpc
    network_name              = var.network_name != "" ? var.network_name : "dc-vpc"
    subnet_cidr               = var.network_subnet_cidr
    enable_cloud_nat          = var.network_enable_cloud_nat
    enable_flow_logs          = var.network_enable_flow_logs
    flow_sampling             = var.network_flow_sampling
    existing_network_id       = var.network_existing_network_id
    existing_subnet_id        = var.network_existing_subnet_id
    vpc_egress_mode           = var.network_vpc_egress_mode
  }

  auth_config = {
    dc_api_key_secret_id          = var.auth_dc_api_key_secret_id
    google_datacommons_api_key    = var.auth_google_datacommons_api_key
    google_maps_api_key           = var.auth_google_maps_api_key
    create_google_maps_key        = var.auth_create_google_maps_api_key
    google_maps_allowed_referrers = var.auth_google_maps_allowed_referrers
  }

  redis_config = {
    enable                  = var.enable_redis
    instance_name           = var.redis_instance_name
    memory_size_gb          = var.redis_memory_size_gb
    tier                    = var.redis_tier
    location_id             = var.redis_location_id
    alternative_location_id = var.redis_alternative_location_id
    replica_count           = var.redis_replica_count
    enable_auth             = var.redis_enable_auth
    enable_tls              = var.redis_enable_tls
  }

  ingestion_config = {
    # Global Toggles
    enable_ingestion                        = var.enable_ingestion
    workflow_enable_bigquery_postprocessing = var.ingestion_workflow_enable_bigquery_postprocessing

    # Storage & Paths
    input_path               = trimsuffix(var.ingestion_input_path, "/")
    ingestion_artifacts_path = trimsuffix(var.ingestion_artifacts_path, "/")

    # Preprocessing Job
    preprocessing_job_image             = coalesce(var.ingestion_preprocessing_job_image, "gcr.io/datcom-ci/datacommons-data:${var.dcp_version}")
    preprocessing_job_cpu               = var.ingestion_preprocessing_job_cpu
    preprocessing_job_memory            = var.ingestion_preprocessing_job_memory
    preprocessing_job_timeout           = var.ingestion_preprocessing_job_timeout
    preprocessing_job_machine_type      = var.ingestion_preprocessing_job_machine_type
    preprocessing_job_boot_disk_size_gb = var.ingestion_preprocessing_job_boot_disk_size_gb

    # Postprocessing Job
    postprocessing_job_image   = coalesce(var.ingestion_postprocessing_job_image, "gcr.io/datcom-ci/datacommons-aggregation-helper:${var.dcp_version}")
    postprocessing_job_cpu     = var.ingestion_postprocessing_job_cpu
    postprocessing_job_memory  = var.ingestion_postprocessing_job_memory
    postprocessing_job_timeout = var.ingestion_postprocessing_job_timeout

    # Workflow & Helper Service
    workflow_lock_acquisition_timeout = var.ingestion_workflow_lock_acquisition_timeout
    helper_service_image              = coalesce(var.ingestion_helper_service_image, "gcr.io/datcom-ci/datacommons-ingestion-helper:${var.dcp_version}")

    # Worker Network Configuration (Dataflow & Cloud Batch)
    worker_ip_configuration = var.ingestion_worker_ip_configuration
    worker_subnetwork       = var.ingestion_worker_subnetwork

    # Ingestion Dataflow Template & Worker Configuration
    ingestion_dataflow_template_gcs_path = coalesce(var.ingestion_dataflow_template_gcs_path, "gs://datcom-templates/templates/flex/ingestion-${local.df_template_version}.json")
    rollback_dataflow_template_gcs_path  = coalesce(var.ingestion_rollback_dataflow_template_gcs_path, "gs://datcom-templates/templates/flex/rollback/rollback-${local.df_template_version}.json")
    dataflow_max_workers                 = var.ingestion_dataflow_max_workers
    dataflow_num_workers                 = var.ingestion_dataflow_num_workers
    dataflow_worker_machine_type         = var.ingestion_dataflow_worker_machine_type
    dataflow_autoscaling_algorithm       = var.ingestion_dataflow_autoscaling_algorithm
    dataflow_incremental_write           = var.ingestion_dataflow_incremental_write

    # Ingestion Lock Approaching Retention Alerts & Scheduler Prober
    enable_lock_retention_alerts       = var.ingestion_enable_lock_retention_alerts
    enable_lock_retention_alert_50pct  = var.ingestion_enable_lock_retention_alert_50pct
    enable_lock_retention_alert_90pct  = var.ingestion_enable_lock_retention_alert_90pct
    enable_lock_retention_alert_100pct = var.ingestion_enable_lock_retention_alert_100pct
    lock_alert_notification_channels   = var.ingestion_lock_alert_notification_channels
    enable_lock_status_scheduler       = var.ingestion_enable_lock_status_scheduler
    lock_status_ping_schedule          = var.ingestion_lock_status_ping_schedule
  }

  load_balancer_config = {
    enable                         = var.enable_load_balancer
    enable_cloud_armor             = var.load_balancer_enable_cloud_armor
    rate_limit_requests_per_minute = var.load_balancer_rate_limit_requests_per_minute
    rate_limit_ban_duration_sec    = var.load_balancer_rate_limit_ban_duration_sec
    enable_owasp_waf_rules         = var.load_balancer_enable_owasp_waf_rules
    allowed_ip_ranges              = var.load_balancer_allowed_ip_ranges
    domains                        = var.load_balancer_domains
    https_redirect                 = var.load_balancer_https_redirect
  }
}

module "stack" {
  # DO NOT CHANGE the format of the source line below. 
  # The Data Commons CLI relies on matching 'source = "./modules/stack"' to generate user scaffolding.
  source = "./modules/stack"

  global                                     = local.global_config
  network_config                             = local.network_config
  spanner_config                             = local.spanner_config
  storage_create_artifacts_bucket            = var.storage_create_artifacts_bucket
  storage_artifacts_bucket_name              = var.storage_artifacts_bucket_name
  storage_artifacts_bucket_enable_versioning = var.storage_artifacts_bucket_enable_versioning
  datacommons_services_config                = local.datacommons_services_config
  auth_config                                = local.auth_config
  redis_config                               = local.redis_config
  ingestion_config                           = local.ingestion_config
  load_balancer_config                       = local.load_balancer_config

  depends_on = [google_project_service.apis]
}
