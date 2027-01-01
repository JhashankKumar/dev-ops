output "vpc_id" {
  description = "TicketFlow VPC identifier."
  value       = aws_vpc.ticketflow.id
}

output "eks_cluster_name" {
  description = "EKS cluster name."
  value       = aws_eks_cluster.ticketflow.name
}

output "eks_cluster_endpoint" {
  description = "Private EKS API endpoint; reachable only from the VPC."
  value       = aws_eks_cluster.ticketflow.endpoint
}

output "rds_endpoint" {
  description = "Private PostgreSQL endpoint and port."
  value       = "${aws_db_instance.ticketflow.address}:${aws_db_instance.ticketflow.port}"
}

output "rds_master_secret_arn" {
  description = "Secrets Manager ARN for the RDS-managed master credential."
  value       = aws_db_instance.ticketflow.master_user_secret[0].secret_arn
}

output "ecr_repository_urls" {
  description = "Immutable ECR repository URLs keyed by canonical TicketFlow service name."
  value = {
    for name, repository in aws_ecr_repository.service :
    name => repository.repository_url
  }
}
