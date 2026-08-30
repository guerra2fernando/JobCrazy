resource "aws_ecs_cluster" "career_agent" {
  name = "career-agent-cluster-${var.environment}"
}

# ----------------------------------------------------
# IAM Execution Role & Task Role
# ----------------------------------------------------
resource "aws_iam_role" "ecs_execution_role" {
  name = "career-agent-ecs-execution-role-${var.environment}"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action = "sts:AssumeRole"
      Effect = "Allow"
      Principal = {
        Service = "ecs-tasks.amazonaws.com"
      }
    }]
  })
}

resource "aws_iam_role_policy_attachment" "ecs_execution_policy" {
  role       = aws_iam_role.ecs_execution_role.name
  policy_arn = "arn:aws:iam::aws:policy/service-role/AmazonECSTaskExecutionRolePolicy"
}

# Allow execution role to pull secrets into container env vars
resource "aws_iam_role_policy" "ecs_execution_secrets" {
  name = "career-agent-execution-secrets-${var.environment}"
  role = aws_iam_role.ecs_execution_role.id

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Effect   = "Allow"
      Action   = ["secretsmanager:GetSecretValue"]
      Resource = "arn:aws:secretsmanager:${var.aws_region}:*:secret:career-agent/*"
    }]
  })
}

resource "aws_iam_role" "ecs_task_role" {
  name = "career-agent-ecs-task-role-${var.environment}"

  assume_role_policy = jsonencode({
    Version = "2012-10-17"
    Statement = [{
      Action = "sts:AssumeRole"
      Effect = "Allow"
      Principal = {
        Service = "ecs-tasks.amazonaws.com"
      }
    }]
  })
}

# Least-Privilege IAM Policy for Application Workloads
resource "aws_iam_policy" "ecs_task_policy" {
  name        = "career-agent-least-privilege-policy-${var.environment}"
  description = "Grant SQS, S3, Secrets Manager, and Bedrock permissions"

  policy = jsonencode({
    Version = "2012-10-17"
    Statement = [
      {
        Effect = "Allow"
        Action = [
          "sqs:ReceiveMessage",
          "sqs:DeleteMessage",
          "sqs:SendMessage",
          "sqs:GetQueueAttributes"
        ]
        Resource = [
          aws_sqs_queue.job_scoring_queue.arn,
          aws_sqs_queue.cv_generation_queue.arn,
          aws_sqs_queue.browser_application_queue.arn,
          aws_sqs_queue.review_queue.arn,
          aws_sqs_queue.discovery_queue.arn
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "s3:GetObject",
          "s3:PutObject",
          "s3:ListBucket"
        ]
        Resource = [
          aws_s3_bucket.career_agent_artifacts.arn,
          "${aws_s3_bucket.career_agent_artifacts.arn}/*"
        ]
      },
      {
        Effect = "Allow"
        Action = [
          "bedrock:InvokeModel",
          "bedrock:InvokeModelWithResponseStream"
        ]
        Resource = "*"
      },
      {
        Effect = "Allow"
        Action = [
          "secretsmanager:GetSecretValue"
        ]
        Resource = "arn:aws:secretsmanager:${var.aws_region}:*:secret:career-agent/*"
      }
    ]
  })
}

resource "aws_iam_role_policy_attachment" "ecs_task_policy_attach" {
  role       = aws_iam_role.ecs_task_role.name
  policy_arn = aws_iam_policy.ecs_task_policy.arn
}

# Fargate Task Definition for API Backend
resource "aws_ecs_task_definition" "api_task" {
  family                   = "career-agent-api"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = "512"
  memory                   = "1024"
  execution_role_arn       = aws_iam_role.ecs_execution_role.arn
  task_role_arn            = aws_iam_role.ecs_task_role.arn

  container_definitions = jsonencode([
    {
      name      = "api"
      image     = "${aws_ecr_repository.repos["api"].repository_url}:latest"
      essential = true
      portMappings = [
        {
          containerPort = 8000
          hostPort      = 8000
        }
      ]
      environment = [
        { name = "ENVIRONMENT", value = var.environment },
        { name = "AWS_REGION", value = var.aws_region },
        { name = "S3_BUCKET_NAME", value = aws_s3_bucket.career_agent_artifacts.id },
        { name = "SQS_JOB_SCORING_QUEUE_URL", value = aws_sqs_queue.job_scoring_queue.url },
        { name = "SQS_CV_GENERATION_QUEUE_URL", value = aws_sqs_queue.cv_generation_queue.url },
        { name = "SQS_BROWSER_APP_QUEUE_URL", value = aws_sqs_queue.browser_application_queue.url },
        { name = "SQS_REVIEW_QUEUE_URL", value = aws_sqs_queue.review_queue.url },
        { name = "SQS_JOB_DISCOVERY_QUEUE_URL", value = aws_sqs_queue.discovery_queue.url }
      ]
      secrets = [
        { name = "MONGODB_URI", valueFrom = "arn:aws:secretsmanager:${var.aws_region}:${data.aws_caller_identity.current.account_id}:secret:career-agent/${var.environment}/mongodb-uri" },
        { name = "JWT_SECRET", valueFrom = "arn:aws:secretsmanager:${var.aws_region}:${data.aws_caller_identity.current.account_id}:secret:career-agent/${var.environment}/jwt-secret" },
        { name = "RESEND_API_KEY", valueFrom = "arn:aws:secretsmanager:${var.aws_region}:${data.aws_caller_identity.current.account_id}:secret:career-agent/${var.environment}/resend-api-key" },
        { name = "SERPAPI_KEY", valueFrom = "arn:aws:secretsmanager:${var.aws_region}:${data.aws_caller_identity.current.account_id}:secret:career-agent/${var.environment}/serpapi-key" }
      ]
      logConfiguration = {
        logDriver = "awslogs"
        options = {
          "awslogs-group"         = "/ecs/career-agent/${var.environment}/api"
          "awslogs-region"        = var.aws_region
          "awslogs-stream-prefix" = "ecs"
          "awslogs-create-group"  = "true"
        }
      }
    }
  ])
}

data "aws_caller_identity" "current" {}
