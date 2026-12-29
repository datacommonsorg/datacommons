

output "spanner_project_id" {
  description = "Project that holds the Spanner instance"
  value       = var.spanner_config.enable ? local.spanner_project_id : null
}

output "spanner_instance_id" {
  value = var.spanner_config.enable ? module.spanner[0].spanner_instance_id : null
}

output "spanner_database_id" {
  value = var.spanner_config.enable ? module.spanner[0].spanner_database_id : null
}

output "datacommons_service_url" {
  description = "The serving URL for Data Commons services (Load Balancer URL if enabled, else Cloud Run URL)"
  value = (
    length(module.load_balancer) > 0 ? module.load_balancer[0].load_balancer_url :
    (length(module.datacommons_services) > 0 ? module.datacommons_services[0].service_url : null)
  )
}

output "datacommons_service_name" {
  value = length(module.datacommons_services) > 0 ? module.datacommons_services[0].service_name : null
}

output "datacommons_service_service_account_email" {
  description = "Email of the service account used by the Data Commons serving service"
  value       = length(module.datacommons_services) > 0 ? module.datacommons_services[0].service_account_email : null
}

output "ingestion_workflow_id" {
  description = "ID of the ingestion Cloud Workflow"
  value       = module.ingestion_workflow.workflow_id
}

output "ingestion_bucket_url" {
  description = "GCS URL pointing directly to the dynamically provisioned bucket for your input graph MCF files"
  value       = var.ingestion_config.enable_ingestion ? module.storage.artifacts_bucket_url : null
}

output "ingestion_workflow_name" {
  description = "Name of the ingestion Cloud Workflow"
  value       = module.ingestion_workflow.workflow_name
}

output "ingestion_service_url" {
  description = "URL of the ingestion support Cloud Run service"
  value       = one(module.ingestion_helper_service[*].ingestion_helper_url)
}

output "ingestion_workflow_service_account_email" {
  description = "Email of the service account used by the ingestion workflow"
  value       = module.ingestion_workflow.service_account_email
}

output "storage_artifacts_bucket_name" {
  description = "Name of the unified GCS bucket for artifacts"
  value       = module.storage.artifacts_bucket_name
}

output "datacommons_services_image" {
  description = "Container image URI used by the Data Commons serving service"
  value       = length(module.datacommons_services) > 0 ? module.datacommons_services[0].image : null
}

output "ingestion_helper_image" {
  description = "Container image URI used by the ingestion helper service"
  value       = one(module.ingestion_helper_service[*].image)
}

output "ingestion_preprocessing_image" {
  description = "Container image URI used by the Cloud Batch preprocessing job"
  value       = var.ingestion_config.enable_ingestion ? module.ingestion_workflow.preprocessing_job_image : null
}

output "ingestion_postprocessing_image" {
  description = "Container image URI used by the Cloud Run postprocessing job"
  value       = var.ingestion_config.enable_ingestion ? module.ingestion_postprocessing_job[0].image : null
}

output "ingestion_dataflow_template_gcs_path" {
  description = "GCS path to the Dataflow flex template specification"
  value       = var.ingestion_config.enable_ingestion ? module.ingestion_workflow.ingestion_dataflow_template_gcs_path : null
}

output "network_id" {
  description = "ID of the VPC network"
  value       = module.network.network_id
}

output "subnet_id" {
  description = "ID of the private subnetwork"
  value       = module.network.subnet_id
}

output "subnet_url" {
  description = "URL / self_link of the private subnetwork"
  value       = module.network.subnet_url
}

output "load_balancer_ip" {
  description = "The external IP address of the External Application Load Balancer."
  value       = length(module.load_balancer) > 0 ? module.load_balancer[0].load_balancer_ip : null
}

output "load_balancer_url" {
  description = "The entrypoint URL for the Load Balancer (https://<first domain> when HTTPS is enabled, else http://<ip>)."
  value       = length(module.load_balancer) > 0 ? module.load_balancer[0].load_balancer_url : null
}

output "load_balancer_ssl_certificate_name" {
  description = "Name of the Google-managed SSL certificate on the Load Balancer (null when HTTPS is disabled)."
  value       = one(module.load_balancer[*].ssl_certificate_name)
}
