variable "aws_region" {
  description = "AWS region used for the TicketFlow environment."
  type        = string
  default     = "us-east-1"
}

variable "project_name" {
  description = "Stable lowercase prefix for TicketFlow resources."
  type        = string
  default     = "ticketflow-dev"

  validation {
    condition     = can(regex("^[a-z][a-z0-9-]{2,19}$", var.project_name))
    error_message = "project_name must be 3-20 lowercase letters, digits, or hyphens and start with a letter."
  }
}

variable "cluster_version" {
  description = "EKS Kubernetes minor version currently supported in aws_region."
  type        = string

  validation {
    condition     = can(regex("^[0-9]+\\.[0-9]+$", var.cluster_version))
    error_message = "cluster_version must be an explicit supported Kubernetes major.minor version."
  }
}

variable "cluster_admin_role_arn" {
  description = "IAM role ARN that receives the explicit EKS cluster-admin access entry."
  type        = string

  validation {
    condition     = can(regex("^arn:[^:]+:iam::[0-9]{12}:role/.+$", var.cluster_admin_role_arn))
    error_message = "cluster_admin_role_arn must be an IAM role ARN in the target account."
  }
}

variable "postgres_engine_version" {
  description = "Explicit PostgreSQL engine version currently offered in aws_region."
  type        = string

  validation {
    condition     = can(regex("^[0-9]+\\.[0-9]+(\\.[0-9]+)?$", var.postgres_engine_version))
    error_message = "postgres_engine_version must be a supported PostgreSQL major.minor[.patch] version."
  }
}

variable "db_instance_class" {
  description = "RDS PostgreSQL instance class; review cost and availability before apply."
  type        = string
  default     = "db.t4g.medium"
}
