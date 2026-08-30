output "s3_bucket_name" {
  value       = aws_s3_bucket.career_agent_artifacts.id
  description = "S3 Bucket Name for CareerAgent artifacts"
}

output "sqs_queue_urls" {
  value = {
    job_scoring         = aws_sqs_queue.job_scoring_queue.url
    cv_generation       = aws_sqs_queue.cv_generation_queue.url
    browser_application = aws_sqs_queue.browser_application_queue.url
    review_queue        = aws_sqs_queue.review_queue.url
    discovery           = aws_sqs_queue.discovery_queue.url
  }
  description = "Map of SQS Queue URLs"
}

output "ecs_cluster_name" {
  value       = aws_ecs_cluster.career_agent.name
  description = "ECS Cluster Name"
}
