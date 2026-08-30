resource "aws_ecs_service" "api" {
  name            = "career-agent-api-${var.environment}"
  cluster         = aws_ecs_cluster.career_agent.id
  task_definition = aws_ecs_task_definition.api_task.arn
  desired_count   = var.environment == "production" ? 2 : 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = aws_subnet.private[*].id
    security_groups  = [aws_security_group.api.id]
    assign_public_ip = false
  }

  load_balancer {
    target_group_arn = aws_lb_target_group.api.arn
    container_name   = "api"
    container_port   = 8000
  }

  depends_on = [aws_lb_listener.http]

  lifecycle {
    ignore_changes = [task_definition, desired_count]
  }
}

# ── Worker task definitions ───────────────────────────────────────────────────

resource "aws_ecs_task_definition" "worker_scoring" {
  family                   = "career-agent-worker-scoring-${var.environment}"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = "256"
  memory                   = "512"
  execution_role_arn       = aws_iam_role.ecs_execution_role.arn
  task_role_arn            = aws_iam_role.ecs_task_role.arn

  container_definitions = jsonencode([{
    name      = "worker-scoring"
    image     = "${aws_ecr_repository.repos["worker"].repository_url}:latest"
    essential = true
    command   = ["python", "-m", "workers.scoring.main", "--sqs"]
    environment = [
      { name = "ENVIRONMENT", value = var.environment },
      { name = "AWS_REGION", value = var.aws_region },
      { name = "SQS_JOB_SCORING_QUEUE_URL", value = aws_sqs_queue.job_scoring_queue.url },
      { name = "SQS_CV_GENERATION_QUEUE_URL", value = aws_sqs_queue.cv_generation_queue.url }
    ]
    secrets = [
      { name = "MONGODB_URI", valueFrom = "arn:aws:secretsmanager:${var.aws_region}:${data.aws_caller_identity.current.account_id}:secret:career-agent/${var.environment}/mongodb-uri" },
      { name = "JWT_SECRET", valueFrom = "arn:aws:secretsmanager:${var.aws_region}:${data.aws_caller_identity.current.account_id}:secret:career-agent/${var.environment}/jwt-secret" }
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = "/ecs/career-agent/${var.environment}/worker-scoring"
        "awslogs-region"        = var.aws_region
        "awslogs-stream-prefix" = "ecs"
        "awslogs-create-group"  = "true"
      }
    }
  }])
}

resource "aws_ecs_task_definition" "worker_application" {
  family                   = "career-agent-worker-application-${var.environment}"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = "256"
  memory                   = "512"
  execution_role_arn       = aws_iam_role.ecs_execution_role.arn
  task_role_arn            = aws_iam_role.ecs_task_role.arn

  container_definitions = jsonencode([{
    name      = "worker-application"
    image     = "${aws_ecr_repository.repos["worker"].repository_url}:latest"
    essential = true
    command   = ["python", "-m", "workers.application.main", "--sqs"]
    environment = [
      { name = "ENVIRONMENT", value = var.environment },
      { name = "AWS_REGION", value = var.aws_region },
      { name = "SQS_CV_GENERATION_QUEUE_URL", value = aws_sqs_queue.cv_generation_queue.url },
      { name = "SQS_BROWSER_APP_QUEUE_URL", value = aws_sqs_queue.browser_application_queue.url }
    ]
    secrets = [
      { name = "MONGODB_URI", valueFrom = "arn:aws:secretsmanager:${var.aws_region}:${data.aws_caller_identity.current.account_id}:secret:career-agent/${var.environment}/mongodb-uri" },
      { name = "JWT_SECRET", valueFrom = "arn:aws:secretsmanager:${var.aws_region}:${data.aws_caller_identity.current.account_id}:secret:career-agent/${var.environment}/jwt-secret" }
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = "/ecs/career-agent/${var.environment}/worker-application"
        "awslogs-region"        = var.aws_region
        "awslogs-stream-prefix" = "ecs"
        "awslogs-create-group"  = "true"
      }
    }
  }])
}

resource "aws_ecs_task_definition" "worker_browser" {
  family                   = "career-agent-worker-browser-${var.environment}"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = "1024"
  memory                   = "2048"
  execution_role_arn       = aws_iam_role.ecs_execution_role.arn
  task_role_arn            = aws_iam_role.ecs_task_role.arn

  container_definitions = jsonencode([{
    name      = "worker-browser"
    image     = "${aws_ecr_repository.repos["browser"].repository_url}:latest"
    essential = true
    command   = ["python", "-m", "workers.browser.main", "--sqs"]
    environment = [
      { name = "ENVIRONMENT", value = var.environment },
      { name = "AWS_REGION", value = var.aws_region },
      { name = "PLAYWRIGHT_HEADLESS", value = "true" },
      { name = "SQS_BROWSER_APP_QUEUE_URL", value = aws_sqs_queue.browser_application_queue.url }
    ]
    secrets = [
      { name = "MONGODB_URI", valueFrom = "arn:aws:secretsmanager:${var.aws_region}:${data.aws_caller_identity.current.account_id}:secret:career-agent/${var.environment}/mongodb-uri" },
      { name = "JWT_SECRET", valueFrom = "arn:aws:secretsmanager:${var.aws_region}:${data.aws_caller_identity.current.account_id}:secret:career-agent/${var.environment}/jwt-secret" }
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = "/ecs/career-agent/${var.environment}/worker-browser"
        "awslogs-region"        = var.aws_region
        "awslogs-stream-prefix" = "ecs"
        "awslogs-create-group"  = "true"
      }
    }
  }])
}

resource "aws_ecs_service" "worker_scoring" {
  name            = "career-agent-worker-scoring-${var.environment}"
  cluster         = aws_ecs_cluster.career_agent.id
  task_definition = aws_ecs_task_definition.worker_scoring.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = aws_subnet.private[*].id
    security_groups  = [aws_security_group.worker.id]
    assign_public_ip = false
  }

  lifecycle {
    ignore_changes = [task_definition, desired_count]
  }
}

resource "aws_ecs_service" "worker_application" {
  name            = "career-agent-worker-application-${var.environment}"
  cluster         = aws_ecs_cluster.career_agent.id
  task_definition = aws_ecs_task_definition.worker_application.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = aws_subnet.private[*].id
    security_groups  = [aws_security_group.worker.id]
    assign_public_ip = false
  }

  lifecycle {
    ignore_changes = [task_definition, desired_count]
  }
}

resource "aws_ecs_service" "worker_browser" {
  name            = "career-agent-worker-browser-${var.environment}"
  cluster         = aws_ecs_cluster.career_agent.id
  task_definition = aws_ecs_task_definition.worker_browser.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = aws_subnet.private[*].id
    security_groups  = [aws_security_group.worker.id]
    assign_public_ip = false
  }

  lifecycle {
    ignore_changes = [task_definition, desired_count]
  }
}

resource "aws_ecs_task_definition" "worker_discovery" {
  family                   = "career-agent-worker-discovery-${var.environment}"
  network_mode             = "awsvpc"
  requires_compatibilities = ["FARGATE"]
  cpu                      = "256"
  memory                   = "512"
  execution_role_arn       = aws_iam_role.ecs_execution_role.arn
  task_role_arn            = aws_iam_role.ecs_task_role.arn

  container_definitions = jsonencode([{
    name      = "worker-discovery"
    image     = "${aws_ecr_repository.repos["worker"].repository_url}:latest"
    essential = true
    command   = ["python", "-m", "workers.discovery.main", "--sqs"]
    environment = [
      { name = "ENVIRONMENT", value = var.environment },
      { name = "AWS_REGION", value = var.aws_region },
      { name = "SQS_JOB_DISCOVERY_QUEUE_URL", value = aws_sqs_queue.discovery_queue.url },
      { name = "SQS_JOB_SCORING_QUEUE_URL", value = aws_sqs_queue.job_scoring_queue.url }
    ]
    secrets = [
      { name = "MONGODB_URI", valueFrom = "arn:aws:secretsmanager:${var.aws_region}:${data.aws_caller_identity.current.account_id}:secret:career-agent/${var.environment}/mongodb-uri" },
      { name = "SERPAPI_KEY", valueFrom = "arn:aws:secretsmanager:${var.aws_region}:${data.aws_caller_identity.current.account_id}:secret:career-agent/${var.environment}/serpapi-key" }
    ]
    logConfiguration = {
      logDriver = "awslogs"
      options = {
        "awslogs-group"         = "/ecs/career-agent/${var.environment}/worker-discovery"
        "awslogs-region"        = var.aws_region
        "awslogs-stream-prefix" = "ecs"
        "awslogs-create-group"  = "true"
      }
    }
  }])
}

resource "aws_ecs_service" "worker_discovery" {
  name            = "career-agent-worker-discovery-${var.environment}"
  cluster         = aws_ecs_cluster.career_agent.id
  task_definition = aws_ecs_task_definition.worker_discovery.arn
  desired_count   = 1
  launch_type     = "FARGATE"

  network_configuration {
    subnets          = aws_subnet.private[*].id
    security_groups  = [aws_security_group.worker.id]
    assign_public_ip = false
  }

  lifecycle {
    ignore_changes = [task_definition, desired_count]
  }
}
