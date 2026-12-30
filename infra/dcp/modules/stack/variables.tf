variable "global" {
  type = object({
    project_id                    = string
    region                        = string
    instance_name                 = string
    stateful_deletion_protection  = bool
    stateless_deletion_protection = bool
    skip_container_restarts       = bool
  })
}

variable "storage_create_artifacts_bucket" {
  type    = bool
  default = true
}

variable "storage_artifacts_bucket_name" {
  type = string
}

variable "storage_artifacts_bucket_enable_versioning" {
  type    = bool
  default = true
}

variable "spanner_config" {
  type = object({
    enable                             = bool
    create_instance                    = bool
    create_db                          = bool
    instance_id                        = string
    database_id                        = string
    version_retention_period           = string
    processing_units                   = optional(number)
    enable_bigquery_connection         = bool
    enable_embeddings_generation       = bool
    bigquery_connection_name           = string
    create_bigquery_reservation        = bool
    bigquery_reservation_slot_capacity = number
    bigquery_reservation_max_slots     = number
  })
}

variable "datacommons_services_config" {
  type = object({
    enable                            = bool
    image                             = optional(string)
    name                              = string
    min_instances                     = number
    max_instances                     = number
    cpu                               = string
    memory                            = string
    google_analytics_tag              = string
    search_scope                      = string
    instructions_path                 = string
    allow_unauthenticated_access      = bool
    restrict_ingress_to_load_balancer = optional(bool, false)
    website_disable_google_maps_api   = bool
    website_search_scope              = optional(string, "")
  })
}

variable "auth_config" {
  type = object({
    dc_api_key_secret_id          = optional(string, "")
    google_datacommons_api_key    = optional(string, "")
    google_maps_api_key           = string
    create_google_maps_key        = bool
    google_maps_allowed_referrers = optional(list(string), [])
  })
}




variable "network_config" {
  description = "Network configuration for DCP compute workloads"
  type = object({
    enable                    = optional(bool, false)
    enable_workload_vpc       = optional(bool, true)
    prune_cloud_run_revisions = optional(bool, false)
    create_vpc                = optional(bool, true)
    network_name              = optional(string, "dc-vpc")
    subnet_cidr               = optional(string, "10.0.0.0/24")
    enable_cloud_nat          = optional(bool, false)
    enable_flow_logs          = optional(bool, true)
    flow_sampling             = optional(number, 1.0)
    existing_network_id       = optional(string, null)
    existing_subnet_id        = optional(string, null)
    vpc_egress_mode           = optional(string, null)
  })
  default = {}
}

variable "redis_config" {
  type = object({
    enable                  = bool
    instance_name           = string
    memory_size_gb          = number
    tier                    = string
    location_id             = string
    alternative_location_id = string
    replica_count           = number
    enable_auth             = optional(bool, true)
    enable_tls              = optional(bool, true)
  })
}

variable "ingestion_config" {
  type = object({
    # Global Toggles
    enable_ingestion                        = bool
    workflow_enable_bigquery_postprocessing = bool

    # Storage & Paths
    input_path               = string
    ingestion_artifacts_path = string

    # Preprocessing Job
    preprocessing_job_image   = optional(string)
    preprocessing_job_cpu     = string
    preprocessing_job_memory  = string
    preprocessing_job_timeout = string

    # Postprocessing Job
    postprocessing_job_image   = optional(string)
    postprocessing_job_cpu     = string
    postprocessing_job_memory  = string
    postprocessing_job_timeout = string

    # Workflow & Helper Service
    workflow_lock_acquisition_timeout = number
    helper_service_image              = optional(string)

    # Internal settings that aren't exposed as root variables. A deployment that needs
    # different values, like base Data Commons, sets them in its own main.tf.
    allow_expanded_input      = optional(bool, false)
    provenance_prefix         = optional(string, "")
    generate_topic_list_edges = optional(bool, true)
    force_combine_nodes       = optional(bool, true)
    aggregation_config_path   = optional(string, "aggregation/configs/common.yaml")

    # Worker Network Configuration (Dataflow & Cloud Batch)
    worker_ip_configuration = optional(string, "WORKER_IP_UNSPECIFIED")
    worker_subnetwork       = optional(string, "")

    # Ingestion Dataflow Template & Worker Configuration
    ingestion_dataflow_template_gcs_path = optional(string)
    rollback_dataflow_template_gcs_path  = optional(string)
    dataflow_max_workers                 = optional(number, 20)
    dataflow_num_workers                 = optional(number, 4)
    dataflow_worker_machine_type         = optional(string, "n2-standard-4")

    # Ingestion Lock Approaching Retention Alerts & Scheduler Prober
    enable_lock_retention_alerts       = optional(bool, false)
    enable_lock_retention_alert_50pct  = optional(bool, true)
    enable_lock_retention_alert_90pct  = optional(bool, true)
    enable_lock_retention_alert_100pct = optional(bool, true)
    lock_alert_notification_channels   = optional(list(string), [])
    enable_lock_status_scheduler       = optional(bool, true)
    lock_status_ping_schedule          = optional(string, "*/10 * * * *")
  })
}

variable "load_balancer_config" {
  type = object({
    enable                         = bool
    enable_cloud_armor             = optional(bool, true)
    rate_limit_requests_per_minute = optional(number, 600)
    rate_limit_ban_duration_sec    = optional(number, 60)
    enable_owasp_waf_rules         = optional(bool, true)
    allowed_ip_ranges              = optional(list(string), ["*"])
    domains                        = optional(list(string), [])
    https_redirect                 = optional(bool, false)
  })
  default = {
    enable                         = false
    enable_cloud_armor             = true
    rate_limit_requests_per_minute = 600
    rate_limit_ban_duration_sec    = 60
    enable_owasp_waf_rules         = true
    allowed_ip_ranges              = ["*"]
    domains                        = []
    https_redirect                 = false
  }
  description = "Configuration for the External Application Load Balancer and Cloud Armor policy in front of Cloud Run."
}

