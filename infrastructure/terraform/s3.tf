resource "aws_s3_bucket" "career_agent_artifacts" {
  bucket        = "career-agent-artifacts-${var.environment}"
  force_destroy = var.environment == "development" ? true : false
}

resource "aws_s3_bucket_public_access_block" "artifacts_public_access" {
  bucket = aws_s3_bucket.career_agent_artifacts.id

  block_public_acls       = true
  block_public_policy     = true
  ignore_public_acls      = true
  restrict_public_buckets = true
}

resource "aws_s3_bucket_server_side_encryption_configuration" "artifacts_encryption" {
  bucket = aws_s3_bucket.career_agent_artifacts.id

  rule {
    apply_server_side_encryption_by_default {
      sse_algorithm = "AES256"
    }
  }
}

resource "aws_s3_bucket_lifecycle_configuration" "artifacts_lifecycle" {
  bucket = aws_s3_bucket.career_agent_artifacts.id

  rule {
    id     = "expire_raw_job_html"
    status = "Enabled"

    filter {
      prefix = "raw_jobs/"
    }

    expiration {
      days = 90
    }
  }
}
