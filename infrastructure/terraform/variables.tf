variable "aws_region" {
  type        = string
  description = "AWS region for deployment"
  default     = "us-east-1"
}

variable "environment" {
  type        = string
  description = "Environment name (development, staging, production)"
  default     = "development"
}

variable "mongodb_atlas_public_key" {
  type        = string
  description = "MongoDB Atlas API Public Key"
  sensitive   = true
  default     = "DUMMY_PUBLIC_KEY"
}

variable "mongodb_atlas_private_key" {
  type        = string
  description = "MongoDB Atlas API Private Key"
  sensitive   = true
  default     = "DUMMY_PRIVATE_KEY"
}

variable "mongodb_atlas_org_id" {
  type        = string
  description = "MongoDB Atlas Organization ID"
  default     = "DUMMY_ORG_ID"
}

variable "mongodb_atlas_db_password" {
  type        = string
  description = "Password for the MongoDB Atlas database user"
  sensitive   = true
}

variable "acm_certificate_arn" {
  type        = string
  description = "ARN of ACM certificate for HTTPS ALB listener (must be in same region as ALB)"
}
