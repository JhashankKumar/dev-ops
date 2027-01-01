terraform {
  required_version = ">= 1.10.0, < 1.11.0"

  required_providers {
    aws = {
      source  = "hashicorp/aws"
      version = "= 5.85.0"
    }
  }

  backend "s3" {}
}
