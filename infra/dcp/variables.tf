# =============================================================================
# Global Configuration
# =============================================================================

variable "project_id" {
  description = "GCP Project ID"
  type        = string
}

variable "region" {
  description = "The default GCP region where regional resources (such as Cloud Run services, Spanner databases, and storage buckets) will be provisioned."
  type        = string
  default     = "us-central1"
}

variable "instance_name" {
  description = "A unique identifier used as a prefix for resource naming. This prevents naming conflicts when deploying multiple isolated environments (like dev, staging, or feature branches) within the same GCP project."
  type        = string
  default     = ""
}

variable "namespace" {
  description = "Deprecated alias for instance_name. Used to maintain backward-compatibility with existing Terraform configurations."
  type        = string
  default     = ""
}

variable "stateful_deletion_protection" {
  description = "Enable deletion protection for stateful resources (Spanner, GCS) to prevent data loss."
  type        = bool
  default     = false
}

variable "stateless_deletion_protection" {
  description = "Enable deletion protection for stateless resources (Cloud Run, Workflows)."
  type        = bool
  default     = false
}

variable "user_project_override" {
  description = "Set to true to specify a quota / billing project with billing_project_id. Default: true."
  type        = bool
  default     = true
}

variable "billing_project_id" {
  description = "If user_project_override is set to true, will use this billing project id. Default: null (will use var.project_id as the billing project)"
  type        = string
  default     = null
}

variable "dcp_version" {
  description = "The version of the Data Commons Platform to deploy. This controls the default tag for Docker images and template paths if specific overrides are not provided."
  type        = string
  default     = "1.2.0"
}

# =============================================================================
# Auth Module
# =============================================================================

variable "auth_dc_api_key_secret_id" {
  description = "Name of the Secret Manager secret in project_id that holds the Data Commons API key used to connect to the remote Base Data Commons instance. Defaults to \"<instance_name>-dc-api-key\", which `datacommons-admin init` creates."
  type        = string
  default     = ""
}

variable "auth_google_datacommons_api_key" {
  description = "Deprecated and ignored: Terraform reads the Data Commons API key from Secret Manager (see auth_dc_api_key_secret_id). Kept only so existing terraform.tfvars files keep working; remove it from terraform.tfvars."
  type        = string
  default     = ""
  sensitive   = true
}

variable "auth_google_maps_api_key" {
  description = "Optional Google Maps API key. If provided, it will be used and Terraform will NOT create a new key (and will destroy any auto-generated key it was previously managing)."
  type        = string
  default     = null
}

variable "auth_create_google_maps_api_key" {
  description = "Whether to automatically create a restricted Google Maps API key. This only applies if auth_google_maps_api_key is not provided (null)."
  type        = bool
  default     = true
}

variable "auth_google_maps_allowed_referrers" {
  description = "A list of HTTP referrers allowed to use the Google Maps API key (e.g. ['https://example.com/*', 'http://localhost:*']). If empty, no browser referrer restrictions are enforced."
  type        = list(string)
  default     = []
}

# =============================================================================
# Storage Module
# =============================================================================

variable "storage_create_artifacts_bucket" {
  description = "Create a dedicated GCS bucket for Data Commons artifacts"
  type        = bool
  default     = true
}

variable "storage_artifacts_bucket_name" {
  description = "The name of the unified GCS bucket for artifacts (serving and ingestion). If not provided, a name will be automatically generated following the pattern [instance_name-]dc-artifacts-[project_id]"
  type        = string
  default     = ""
}

variable "storage_artifacts_bucket_enable_versioning" {
  description = "Enable object versioning on the artifacts GCS bucket. Keeps historical versions of objects when overwritten or deleted."
  type        = bool
  default     = true
}

# =============================================================================
# Network Module
# =============================================================================
# NOTE ON DISABLING / DECOMMISSIONING VPC:
# If you wish to disable or destroy an existing VPC network (enable_network = false),
# Google Cloud requires a two-stage apply to prevent "Subnetwork is in use" errors:
#
#   Stage 1: Detach workloads and prune inactive Cloud Run revisions
#     Set enable_workload_vpc = false (and enable_redis = false if enabled),
#     and set network_prune_cloud_run_revisions = true, keeping enable_network = true.
#     Run `terraform apply`.
#     This detaches Cloud Run and Dataflow, and prunes older 0-traffic revisions
#     that hold Direct VPC Egress (/28) IP reservations.
#
#   Stage 2: Tear down the network infrastructure
#     Set enable_network = false. Run `terraform apply`.
#     The VPC, subnet, router, and NAT will now delete smoothly with no errors.
# =============================================================================

variable "enable_network" {
  description = "Enable VPC networking infrastructure for DCP services and ingestion jobs. NOTE: To decommission, follow the two-stage process: set enable_workload_vpc = false first, apply, then set enable_network = false."
  type        = bool
  default     = false
}

variable "enable_workload_vpc" {
  description = "Whether compute workloads (Cloud Run services, jobs, Dataflow) attach to the VPC. Defaults to true so workloads automatically use the VPC when enable_network = true. Set to false in Stage 1 of VPC decommissioning to cleanly detach workloads before destroying network infrastructure in Stage 2."
  type        = bool
  default     = true
}

variable "network_prune_cloud_run_revisions" {
  description = "Prune inactive (0-traffic) Cloud Run revisions for DCP services (dc-datacommons-service and dc-ingestion-helper). Required when detaching workloads or destroying VPC to release Direct VPC Egress subnet IP reservations."
  type        = bool
  default     = false
}

variable "network_create_vpc" {
  description = "Whether to provision a new custom VPC and subnet. Set to false to attach to an existing/Shared VPC."
  type        = bool
  default     = true
}

variable "network_name" {
  description = "Name of the VPC network (used if network_create_vpc = true or for existing network lookup)."
  type        = string
  default     = "dc-vpc"
}

variable "network_subnet_cidr" {
  description = "CIDR range for the private subnet."
  type        = string
  default     = "10.0.0.0/24"
}

variable "network_enable_cloud_nat" {
  description = "Whether to provision a Cloud Router and Cloud NAT for secure outbound internet egress from private workers."
  type        = bool
  default     = false
}

variable "network_existing_network_id" {
  description = "Network ID or self_link when attaching to an existing/Shared VPC."
  type        = string
  default     = null
}

variable "network_existing_subnet_id" {
  description = "Subnet ID or self_link when attaching to an existing/Shared VPC."
  type        = string
  default     = null
}

variable "network_enable_flow_logs" {
  description = "Enable VPC Flow Logs on the private subnet for network visibility and security forensics."
  type        = bool
  default     = true
}

variable "network_flow_sampling" {
  description = "Sampling rate for VPC Flow Logs between 0.0 and 1.0 (default 1.0 = 100% of packets sampled, CIS GCP Benchmark standard)."
  type        = number
  default     = 1.0
}

variable "network_vpc_egress_mode" {
  description = "VPC egress mode for Cloud Run services and jobs (PRIVATE_RANGES_ONLY or ALL_TRAFFIC). Set to ALL_TRAFFIC to route outbound internet traffic through Cloud NAT."
  type        = string
  default     = "PRIVATE_RANGES_ONLY"
}

# =============================================================================
# Redis Module
# =============================================================================

variable "enable_redis" {
  description = "Enable a Memorystore Redis instance for caching. NOTE: Cloud Memorystore instances only have private IP addresses and require VPC networking (enable_network = true) to be accessible from Cloud Run services."
  type        = bool
  default     = false
}

variable "redis_instance_name" {
  description = "The name of the Redis instance. If not provided, a name will be automatically generated following the pattern [instance_name-]dc-redis-instance"
  type        = string
  default     = ""
}

variable "redis_memory_size_gb" {
  description = "The memory capacity of the Redis instance in GB"
  type        = number
  default     = 2
}

variable "redis_tier" {
  description = "The service tier of the Redis instance (BASIC or STANDARD_HA)"
  type        = string
  default     = "STANDARD_HA"
}

variable "redis_location_id" {
  description = "The primary zone where the Redis instance will be located"
  type        = string
  default     = null
}

variable "redis_alternative_location_id" {
  description = "The alternative zone for the failover Redis instance (required for STANDARD_HA tier)"
  type        = string
  default     = null
}

variable "redis_replica_count" {
  description = "The number of read replicas for the Redis instance"
  type        = number
  default     = 1
}

variable "redis_enable_auth" {
  description = "Enable Redis AUTH (password authentication) on the Memorystore instance. When true, the auto-generated AUTH password is stored in Secret Manager and mounted as REDIS_PASSWORD on DCP services."
  type        = bool
  default     = true
}

variable "redis_enable_tls" {
  description = "Enable in-transit TLS encryption (SERVER_AUTHENTICATION) on the Memorystore instance. When true, the auto-generated CA certificate is passed as REDIS_CA_CERT on DCP services."
  type        = bool
  default     = true
}

# =============================================================================
# Spanner Module
# =============================================================================

variable "enable_spanner" {
  description = "Enable Cloud Spanner database"
  type        = bool
  default     = true
}

variable "spanner_create_instance" {
  description = "Create a new Spanner instance"
  type        = bool
  default     = false
}

variable "spanner_create_database" {
  description = "Create a new Spanner database within the specified spanner_instance_id"
  type        = bool
  default     = true
}

variable "spanner_instance_id" {
  description = "The ID of the Spanner instance. If not provided, a name will be automatically generated following the pattern [instance_name-]dc-instance"
  type        = string
  default     = ""
}

variable "spanner_database_id" {
  description = "The ID of the Spanner database. If not provided, a name will be automatically generated following the pattern [instance_name-]dc-db"
  type        = string
  default     = ""
}

variable "spanner_version_retention_period" {
  description = "Spanner database version retention period (e.g., 24h)"
  type        = string
  default     = "24h"
}

variable "spanner_processing_units" {
  description = "Compute capacity for the Spanner instance in processing units (1000 = 1 node). Defaults to 100 if not specified."
  type        = number
  default     = null
}

variable "spanner_enable_bigquery_connection" {
  description = "Enable BigQuery connection to allow querying Spanner data via BigQuery."
  type        = bool
  default     = true
}

variable "spanner_enable_embeddings_generation" {
  description = "Enable embedding generation in Spanner"
  type        = bool
  default     = true
}

variable "spanner_bigquery_connection_name" {
  description = "The name of the BigQuery external connection to Spanner"
  type        = string
  default     = "spanner_connection"
}

variable "spanner_create_bigquery_reservation" {
  description = "Create a dedicated BigQuery reservation for federation queries"
  type        = bool
  default     = false
}

variable "spanner_bigquery_reservation_slot_capacity" {
  description = "Baseline compute slots for the BigQuery reservation"
  type        = number
  default     = 0
}

variable "spanner_bigquery_reservation_max_slots" {
  description = "Maximum slots for BigQuery reservation autoscaling"
  type        = number
  default     = 100
}

# =============================================================================
# Datacommons Services Module
# =============================================================================

variable "enable_datacommons_services" {
  description = "Enable the main Data Commons services"
  type        = bool
  default     = true
}

variable "datacommons_services_image" {
  description = "Docker image URL for the main Data Commons services. If not provided (null), defaults to the stable image defined in the services module (modules/datacommons_services/variables.tf)."
  type        = string
  default     = null
}

variable "datacommons_services_name" {
  description = "Cloud Run service name for the main Data Commons services"
  type        = string
  default     = "datacommons-service"
}

variable "datacommons_services_min_instances" {
  description = "Minimum number of instances for the Data Commons services"
  type        = number
  default     = 1
}

variable "datacommons_services_max_instances" {
  description = "Maximum number of instances for the Data Commons services"
  type        = number
  default     = 3
}

variable "datacommons_services_cpu" {
  description = "CPU limit for the Data Commons services container"
  type        = string
  default     = "4"
}

variable "datacommons_services_memory" {
  description = "Memory limit for the Data Commons services container"
  type        = string
  default     = "16G"
}

variable "datacommons_services_allow_unauthenticated_access" {
  description = "Allow unauthenticated access to the public-facing services of the Data Commons Platform"
  type        = bool
  default     = false
}

variable "datacommons_services_restrict_ingress_to_load_balancer" {
  description = "Restrict the Data Commons serving Cloud Run service to accept traffic only from Google Cloud Load Balancers (and internal VPC traffic), disabling direct access via the run.app URL. Set to true when fronting the service with your own load balancer. Automatically enforced when enable_load_balancer = true."
  type        = bool
  default     = false
}

variable "datacommons_services_google_analytics_tag_id" {
  description = "Google Analytics tag ID for frontend usage tracking (only relevant if the website is deployed)"
  type        = string
  default     = null
}

variable "datacommons_services_website_disable_google_maps_api" {
  description = "Disable Google Maps integration for the website"
  type        = bool
  default     = false
}

variable "datacommons_services_mcp_search_scope" {
  description = "Controls the datasets (base and/or custom) that are searched in response to AI queries"
  type        = string
  default     = "base_and_custom"
}

variable "datacommons_services_mcp_instructions_path" {
  description = "Directory path for customized instructions for server tools and agents"
  type        = string
  default     = null
}

variable "datacommons_services_website_search_scope" {
  description = "Controls the scope for indicator resolution on the website Explore page (e.g., restricting queries to custom variables). Valid values are 'base_only', 'custom_only', 'base_and_custom'."
  type        = string
  default     = "base_and_custom"
}

# =============================================================================
# Load Balancer Module
# =============================================================================

variable "enable_load_balancer" {
  description = "Enable External Application Load Balancer in front of Data Commons Cloud Run serving service."
  type        = bool
  default     = false
}

variable "load_balancer_enable_cloud_armor" {
  description = "Enable Cloud Armor security policy with IP rate limiting and WAF rules on the load balancer backend (only applies when enable_load_balancer = true)."
  type        = bool
  default     = true
}

variable "load_balancer_rate_limit_requests_per_minute" {
  description = "Maximum requests per minute allowed per client IP before rate limiting (HTTP 429) is enforced by Cloud Armor."
  type        = number
  default     = 600

  validation {
    condition     = var.load_balancer_rate_limit_requests_per_minute > 0
    error_message = "The load_balancer_rate_limit_requests_per_minute must be a positive integer."
  }
}

variable "load_balancer_rate_limit_ban_duration_sec" {
  description = "Duration in seconds a client IP that exceeded the Cloud Armor rate limit stays banned (HTTP 429) after its request rate falls back below the threshold. Total lockout can therefore approach the 60s counting interval plus this value."
  type        = number
  default     = 60

  validation {
    condition     = var.load_balancer_rate_limit_ban_duration_sec >= 60 && var.load_balancer_rate_limit_ban_duration_sec <= 3600
    error_message = "The load_balancer_rate_limit_ban_duration_sec must be between 60 and 3600 seconds."
  }
}

variable "load_balancer_enable_owasp_waf_rules" {
  description = "Enable preconfigured OWASP Top 10 WAF protection rules (XSS, LFI) in Cloud Armor."
  type        = bool
  default     = true
}

variable "load_balancer_allowed_ip_ranges" {
  description = "List of CIDR IP ranges allowed to access the Load Balancer. Defaults to ['*'] (all public IPs)."
  type        = list(string)
  default     = ["*"]

  validation {
    condition     = length(var.load_balancer_allowed_ip_ranges) > 0 && length(var.load_balancer_allowed_ip_ranges) <= 10
    error_message = "The load_balancer_allowed_ip_ranges list must contain between 1 and 10 CIDR ranges (or ['*'])."
  }

  validation {
    condition     = alltrue([for r in var.load_balancer_allowed_ip_ranges : r == "*" || can(cidrhost(r, 0))])
    error_message = "Each entry in load_balancer_allowed_ip_ranges must be a valid CIDR range (e.g. '203.0.113.4/32') or '*'."
  }

  validation {
    condition     = !contains(var.load_balancer_allowed_ip_ranges, "*") || length(var.load_balancer_allowed_ip_ranges) == 1
    error_message = "When '*' is used in load_balancer_allowed_ip_ranges it must be the only entry."
  }
}

variable "load_balancer_domains" {
  description = "Domains to serve the Data Commons APIs (/core/api/*) and MCP endpoint (/mcp) over HTTPS on the load balancer, using a Google-managed certificate (e.g. [\"data.example.org\"]). Requires a DNS A record per domain pointing at the load_balancer_ip output. Empty = HTTP only. Website routes, if deployed, also require HTTPS behind the load balancer."
  type        = list(string)
  default     = []

  validation {
    condition     = length(var.load_balancer_domains) <= 100 && alltrue([for d in var.load_balancer_domains : can(regex("^([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\\.)+[a-z]{2,63}$", d))])
    error_message = "load_balancer_domains must contain at most 100 lowercase fully-qualified hostnames (e.g. 'data.example.org'); wildcards and IP addresses are not supported."
  }
}

variable "load_balancer_https_redirect" {
  description = "When load_balancer_domains is set, redirect HTTP (port 80) to HTTPS at the load balancer. Defaults to false so HTTP keeps working while the certificate provisions; set to true once the certificate is ACTIVE."
  type        = bool
  default     = false
}



# =============================================================================
# Ingestion - Preprocessing Job
# =============================================================================

variable "ingestion_preprocessing_job_image" {
  description = "Docker image URL for the data ingestion pre-processing job. If not provided (null), defaults to the stable image defined in the preprocessing module (modules/ingestion/preprocessing_job/variables.tf)."
  type        = string
  default     = null
}

variable "ingestion_preprocessing_job_cpu" {
  description = "CPU limit in milliCPUs for the pre-processing Cloud Batch container (e.g. '8000' for 8 vCPUs)"
  type        = string
  default     = "8000"

  validation {
    condition     = can(regex("^[0-9]+$", var.ingestion_preprocessing_job_cpu)) && tonumber(var.ingestion_preprocessing_job_cpu) >= 1000
    error_message = "The ingestion_preprocessing_job_cpu must be an integer representing at least 1000 milliCPUs (1 vCPU, e.g. '8000')."
  }
}

variable "ingestion_preprocessing_job_memory" {
  description = "Memory limit in MiB for the pre-processing Cloud Batch container (e.g. '32768' for 32GiB)"
  type        = string
  default     = "32768"

  validation {
    condition     = can(regex("^[0-9]+$", var.ingestion_preprocessing_job_memory)) && tonumber(var.ingestion_preprocessing_job_memory) >= 1024
    error_message = "The ingestion_preprocessing_job_memory must be an integer representing at least 1024 MiB (1 GiB, e.g. '32768')."
  }
}

variable "ingestion_preprocessing_job_timeout" {
  description = "Request timeout for the pre-processing job"
  type        = string
  default     = "21600s"
}

variable "ingestion_preprocessing_job_machine_type" {
  description = "Optional GCE machine type for the pre-processing Cloud Batch VM (e.g. 'c4d-standard-384'). When empty, Cloud Batch auto-selects a machine type from cpu/memory (up to 128 vCPUs)."
  type        = string
  default     = ""
  nullable    = false
}

variable "ingestion_preprocessing_job_boot_disk_size_gb" {
  description = "Boot disk size in GiB for the pre-processing Cloud Batch VM when ingestion_preprocessing_job_machine_type is set (uses hyperdisk-balanced for c3/c4 families, pd-balanced otherwise)."
  type        = number
  default     = 200
  nullable    = false

  validation {
    condition     = var.ingestion_preprocessing_job_boot_disk_size_gb >= 10 && floor(var.ingestion_preprocessing_job_boot_disk_size_gb) == var.ingestion_preprocessing_job_boot_disk_size_gb
    error_message = "The ingestion_preprocessing_job_boot_disk_size_gb must be an integer >= 10 GiB."
  }
}

# =============================================================================
# Ingestion - Postprocessing Job
# =============================================================================

variable "ingestion_postprocessing_job_image" {
  description = "Docker image URL for the data ingestion post-processing aggregation job. If not provided (null), defaults to the stable image tagged with dcp_version."
  type        = string
  default     = null
}

variable "ingestion_postprocessing_job_cpu" {
  description = "CPU limit for the post-processing job container"
  type        = string
  default     = "2"
}

variable "ingestion_postprocessing_job_memory" {
  description = "Memory limit for the post-processing job container"
  type        = string
  default     = "8Gi"
}

variable "ingestion_postprocessing_job_timeout" {
  description = "Execution timeout for the post-processing job"
  type        = string
  default     = "21600s"
}

variable "ingestion_input_path" {
  description = "Path within the bucket where raw files are uploaded"
  type        = string
  default     = "ingestion/input"
}

# =============================================================================
# Ingestion - Workflow
# =============================================================================

variable "enable_ingestion" {
  description = "Enable the complete end-to-end Data Commons Ingestion workflow stack"
  type        = bool
  default     = true
}

variable "ingestion_workflow_lock_acquisition_timeout" {
  description = "Timeout for the ingestion lock in seconds"
  type        = number
  default     = 82800
}

variable "ingestion_workflow_enable_bigquery_postprocessing" {
  description = "Enable BigQuery post-processing (aggregation) in the ingestion workflow"
  type        = bool
  default     = true
}

variable "ingestion_artifacts_path" {
  description = "Path where pre-processed files are placed for the next stage"
  type        = string
  default     = "ingestion/internal"
}

# =============================================================================
# Ingestion - Helper Service
# =============================================================================

variable "ingestion_helper_service_image" {
  description = "Docker image URL for the ingestion support service. If not provided (null), defaults to the stable image defined in the helper service module (modules/ingestion/helper_service/variables.tf)."
  type        = string
  default     = null
}

# =============================================================================
# Ingestion - Worker Network Configuration (Dataflow & Cloud Batch)
# =============================================================================

variable "ingestion_worker_ip_configuration" {
  description = "IP configuration for ingestion workers (Dataflow and Cloud Batch): WORKER_IP_UNSPECIFIED, WORKER_IP_PUBLIC, WORKER_IP_PRIVATE. Set to WORKER_IP_PRIVATE when a compute.vmExternalIpAccess org policy restricts VMs from obtaining external IPs. NOTE: WORKER_IP_PRIVATE requires enable_network = true or an explicitly configured ingestion_worker_subnetwork."
  type        = string
  default     = "WORKER_IP_UNSPECIFIED"
}

variable "ingestion_worker_subnetwork" {
  description = "Subnetwork for ingestion workers (Dataflow and Cloud Batch). Automatically populated from the network module when enable_network = true. If enable_network = false and WORKER_IP_PRIVATE is used, this variable must be explicitly provided. Format: regions/{region}/subnetworks/{subnetwork} or full self_link."
  type        = string
  default     = ""
}

# =============================================================================
# Ingestion - Dataflow Template Configuration
# =============================================================================

variable "ingestion_dataflow_template_gcs_path" {
  description = "GCS path to the ingestion Dataflow Flex Template container spec. If not provided (null), defaults to the stable ingestion template pinned to dcp_version."
  type        = string
  default     = null
}

variable "ingestion_rollback_dataflow_template_gcs_path" {
  description = "GCS path to the rollback Dataflow Flex Template container spec. If not provided (null), defaults to the stable rollback template pinned to dcp_version."
  type        = string
  default     = null
}

variable "ingestion_dataflow_max_workers" {
  description = "Maximum number of Dataflow worker VMs for autoscaling during ingestion."
  type        = number
  default     = 20

  validation {
    condition     = var.ingestion_dataflow_max_workers > 0
    error_message = "The ingestion_dataflow_max_workers must be a positive integer."
  }
}

variable "ingestion_dataflow_num_workers" {
  description = "Initial number of Dataflow worker VMs to launch during ingestion."
  type        = number
  default     = 4

  validation {
    condition     = var.ingestion_dataflow_num_workers > 0
    error_message = "The ingestion_dataflow_num_workers must be a positive integer."
  }
}

variable "ingestion_dataflow_worker_machine_type" {
  description = "GCP Compute Engine machine type for Dataflow worker VMs."
  type        = string
  default     = "n2-standard-4"

  validation {
    condition     = length(var.ingestion_dataflow_worker_machine_type) > 0
    error_message = "The ingestion_dataflow_worker_machine_type must not be empty."
  }
}

variable "ingestion_dataflow_autoscaling_algorithm" {
  description = "Dataflow worker autoscaling algorithm ('THROUGHPUT_BASED' or 'NONE'). Use 'NONE' for large bulk Spanner writes to prevent CPU-based scale-down during I/O-bound commits."
  type        = string
  default     = "THROUGHPUT_BASED"
  nullable    = false

  validation {
    condition     = contains(["THROUGHPUT_BASED", "NONE"], var.ingestion_dataflow_autoscaling_algorithm)
    error_message = "The ingestion_dataflow_autoscaling_algorithm must be 'THROUGHPUT_BASED' or 'NONE'."
  }
}

variable "ingestion_dataflow_incremental_write" {
  description = "When true, Dataflow diffs incoming TimeSeries/Observation/Edge rows against Spanner (using Data Boost) and writes only changes instead of deleting and rewriting the provenance."
  type        = bool
  default     = false
  nullable    = false
}

variable "skip_container_restarts" {
  description = "Set to true to skip updating container restart timestamps, speeding up terraform apply when container images have not changed."
  type        = bool
  default     = false
}

variable "ingestion_enable_lock_retention_alerts" {
  description = "Toggle to enable/disable all Ingestion Lock retention alerts (50% warning, 90% warning, 100% critical). Default: false."
  type        = bool
  default     = false
}

variable "ingestion_enable_lock_retention_alert_50pct" {
  description = "Enable the 50% retention window warning alert. Default: true."
  type        = bool
  default     = true
}

variable "ingestion_enable_lock_retention_alert_90pct" {
  description = "Enable the 90% retention window warning alert. Default: true."
  type        = bool
  default     = true
}

variable "ingestion_enable_lock_retention_alert_100pct" {
  description = "Enable the 100% retention horizon breach critical alert. Default: true."
  type        = bool
  default     = true
}

variable "ingestion_lock_alert_notification_channels" {
  description = "List of Cloud Monitoring notification channel IDs to notify when ingestion lock duration alerts trigger."
  type        = list(string)
  default     = []
}

variable "ingestion_enable_lock_status_scheduler" {
  description = "Enable Cloud Scheduler job to periodically ping /database/lock status for retention SLA monitoring. Requires ingestion_enable_lock_retention_alerts to be set to true."
  type        = bool
  default     = true
}

variable "ingestion_lock_status_ping_schedule" {
  description = "Cron schedule expression for the lock status probe job (e.g., '*/10 * * * *')."
  type        = string
  default     = "*/10 * * * *"
}

check "ingestion_dataflow_workers_limits" {
  assert {
    condition     = var.ingestion_dataflow_max_workers >= var.ingestion_dataflow_num_workers
    error_message = "The ingestion_dataflow_max_workers must be greater than or equal to ingestion_dataflow_num_workers."
  }
}

