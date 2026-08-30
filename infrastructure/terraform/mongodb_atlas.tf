resource "mongodbatlas_project" "career_agent_project" {
  name   = "CareerAgent-${var.environment}"
  org_id = var.mongodb_atlas_org_id
}

resource "mongodbatlas_cluster" "career_agent_cluster" {
  project_id   = mongodbatlas_project.career_agent_project.id
  name         = "career-agent-cluster-${var.environment}"
  cluster_type = "REPLICASET"

  provider_name               = "TENANT"
  backing_provider_name       = "AWS"
  provider_region_name        = "US_EAST_1"
  provider_instance_size_name = "M0"
}

resource "mongodbatlas_database_user" "db_user" {
  username           = "career_agent_user"
  password           = var.mongodb_atlas_db_password
  project_id         = mongodbatlas_project.career_agent_project.id
  auth_database_name = "admin"

  roles {
    role_name     = "readWrite"
    database_name = "career_agent"
  }
}

resource "mongodbatlas_project_ip_access_list" "ip_access" {
  project_id = mongodbatlas_project.career_agent_project.id
  cidr_block = "0.0.0.0/0"
  comment    = "Allow application traffic from ECS Fargate"
}
