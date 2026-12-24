
output "spanner_instance_id" {
  value = module.stack.spanner_instance_id
}

output "spanner_database_id" {
  value = module.stack.spanner_database_id
}

output "datacommons_service_url" {
  value = module.stack.datacommons_service_url
}

output "datacommons_service_name" {
  value = module.stack.datacommons_service_name
}

output "datacommons_service_service_account_email" {
  description = "Email of the service account used by the Data Commons serving service"
  value       = module.stack.datacommons_service_service_account_email
}

output "ingestion_workflow_id" {
  description = "ID of the ingestion Cloud Workflows orchestrator"
  value       = module.stack.ingestion_workflow_id
}

output "ingestion_bucket_url" {
  description = "GCS URL pointing directly to the dynamically provisioned bucket for your input graph MCF files"
  value       = module.stack.ingestion_bucket_url
}

output "ingestion_workflow_name" {
  description = "Name of the ingestion Cloud Workflows orchestrator"
  value       = module.stack.ingestion_workflow_name
}

output "ingestion_service_url" {
  description = "URL of the ingestion support Cloud Run service"
  value       = module.stack.ingestion_service_url
}

output "ingestion_workflow_service_account_email" {
  description = "Email of the service account used by the ingestion workflow"
  value       = module.stack.ingestion_workflow_service_account_email
}

output "storage_artifacts_bucket_name" {
  description = "Name of the unified GCS bucket for artifacts"
  value       = module.stack.storage_artifacts_bucket_name
}

output "datacommons_services_image" {
  description = "Container image URI used by the Data Commons serving service"
  value       = module.stack.datacommons_services_image
}

output "ingestion_helper_image" {
  description = "Container image URI used by the ingestion helper service"
  value       = module.stack.ingestion_helper_image
}

output "ingestion_preprocessing_image" {
  description = "Container image URI used by the Cloud Batch preprocessing job"
  value       = module.stack.ingestion_preprocessing_image
}

output "ingestion_postprocessing_image" {
  description = "Container image URI used by the Cloud Run postprocessing job"
  value       = module.stack.ingestion_postprocessing_image
}

output "ingestion_dataflow_template_gcs_path" {
  description = "GCS path to the Dataflow flex template specification"
  value       = module.stack.ingestion_dataflow_template_gcs_path
}

output "project_id" {
  description = "The GCP project ID where resources are deployed"
  value       = var.project_id
}

output "dcp_version" {
  description = "The version of the Data Commons Platform configured for this deployment"
  value       = var.dcp_version
}

output "region" {
  description = "The GCP region where resources are deployed"
  value       = var.region
}

output "ingestion_input_path" {
  description = "The GCS root directory where input data files are stored."
  value       = var.ingestion_input_path
}

output "ingestion_artifacts_path" {
  description = "The GCS path to input files in the artifacts bucket."
  value       = var.ingestion_artifacts_path
}
output "network_id" {
  description = "ID of the VPC network"
  value       = module.stack.network_id
}

output "subnet_id" {
  description = "ID of the private subnetwork"
  value       = module.stack.subnet_id
}

output "subnet_url" {
  description = "URL / self_link of the private subnetwork"
  value       = module.stack.subnet_url
}

output "load_balancer_ip" {
  description = "The external IP address of the External Application Load Balancer."
  value       = module.stack.load_balancer_ip
}

output "load_balancer_url" {
  description = "The entrypoint URL for the Load Balancer (https://<first domain> when HTTPS is enabled, else http://<ip>)."
  value       = module.stack.load_balancer_url
}

output "load_balancer_ssl_certificate_name" {
  description = "Name of the Google-managed SSL certificate on the Load Balancer (null when HTTPS is disabled). Check provisioning with: gcloud compute ssl-certificates describe <name> --global"
  value       = module.stack.load_balancer_ssl_certificate_name
}
