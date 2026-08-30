resource "aws_sqs_queue" "discovery_dlq" {
  name                      = "job-discovery-queue-dlq"
  message_retention_seconds = 1209600
}

resource "aws_sqs_queue" "discovery_queue" {
  name                       = "job-discovery-queue"
  visibility_timeout_seconds = 300
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.discovery_dlq.arn
    maxReceiveCount     = 3
  })
}

# ----------------------------------------------------
# Dead Letter Queues (DLQs)
# ----------------------------------------------------
resource "aws_sqs_queue" "job_scoring_dlq" {
  name                      = "job-scoring-queue-dlq"
  message_retention_seconds = 1209600 # 14 days
}

resource "aws_sqs_queue" "cv_generation_dlq" {
  name                      = "cv-generation-queue-dlq"
  message_retention_seconds = 1209600
}

resource "aws_sqs_queue" "browser_application_dlq" {
  name                      = "browser-application-queue-dlq"
  message_retention_seconds = 1209600
}

resource "aws_sqs_queue" "review_dlq" {
  name                      = "review-queue-dlq"
  message_retention_seconds = 1209600
}

# ----------------------------------------------------
# Main Queues
# ----------------------------------------------------
resource "aws_sqs_queue" "job_scoring_queue" {
  name                       = "job-scoring-queue"
  visibility_timeout_seconds = 300
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.job_scoring_dlq.arn
    maxReceiveCount     = 3
  })
}

resource "aws_sqs_queue" "cv_generation_queue" {
  name                       = "cv-generation-queue"
  visibility_timeout_seconds = 600
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.cv_generation_dlq.arn
    maxReceiveCount     = 3
  })
}

resource "aws_sqs_queue" "browser_application_queue" {
  name                       = "browser-application-queue"
  visibility_timeout_seconds = 900
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.browser_application_dlq.arn
    maxReceiveCount     = 3
  })
}

resource "aws_sqs_queue" "review_queue" {
  name                       = "review-queue"
  visibility_timeout_seconds = 300
  redrive_policy = jsonencode({
    deadLetterTargetArn = aws_sqs_queue.review_dlq.arn
    maxReceiveCount     = 5
  })
}
