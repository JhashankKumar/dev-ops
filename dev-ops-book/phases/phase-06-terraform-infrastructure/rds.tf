resource "aws_kms_key" "ticketflow" {
  description             = "Encryption key for TicketFlow RDS and EKS secrets"
  deletion_window_in_days = 30
  enable_key_rotation     = true

  tags = {
    Name = "${var.project_name}-data"
  }
}

resource "aws_kms_alias" "ticketflow" {
  name          = "alias/${var.project_name}-data"
  target_key_id = aws_kms_key.ticketflow.key_id
}

resource "aws_db_subnet_group" "ticketflow" {
  name       = "${var.project_name}-data"
  subnet_ids = [for subnet in aws_subnet.data : subnet.id]

  tags = {
    Name = "${var.project_name}-data"
  }
}

resource "aws_security_group" "rds" {
  name        = "${var.project_name}-rds"
  description = "PostgreSQL ingress from the TicketFlow EKS cluster only."
  vpc_id      = aws_vpc.ticketflow.id
  egress      = []

  tags = {
    Name = "${var.project_name}-rds"
  }
}

resource "aws_vpc_security_group_ingress_rule" "rds_from_eks" {
  security_group_id            = aws_security_group.rds.id
  referenced_security_group_id = aws_eks_cluster.ticketflow.vpc_config[0].cluster_security_group_id
  description                  = "PostgreSQL from EKS-managed nodes."
  from_port                    = 5432
  to_port                      = 5432
  ip_protocol                  = "tcp"
}

resource "aws_db_instance" "ticketflow" {
  identifier                      = "${var.project_name}-postgres"
  engine                          = "postgres"
  engine_version                  = var.postgres_engine_version
  instance_class                  = var.db_instance_class
  allocated_storage               = 100
  max_allocated_storage           = 500
  storage_type                    = "gp3"
  storage_encrypted               = true
  kms_key_id                      = aws_kms_key.ticketflow.arn
  db_name                         = "ticketflow"
  username                        = "ticketflow_admin"
  manage_master_user_password     = true
  master_user_secret_kms_key_id   = aws_kms_key.ticketflow.arn
  port                            = 5432
  multi_az                        = true
  publicly_accessible             = false
  db_subnet_group_name            = aws_db_subnet_group.ticketflow.name
  vpc_security_group_ids          = [aws_security_group.rds.id]
  backup_retention_period         = 7
  backup_window                   = "04:00-05:00"
  maintenance_window              = "sun:06:00-sun:07:00"
  auto_minor_version_upgrade      = true
  enabled_cloudwatch_logs_exports = ["postgresql", "upgrade"]
  deletion_protection             = true
  skip_final_snapshot             = false
  final_snapshot_identifier       = "${var.project_name}-final-snapshot"
  apply_immediately               = false

  tags = {
    Name = "${var.project_name}-postgres"
  }
}
