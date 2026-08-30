from pydantic_settings import BaseSettings, SettingsConfigDict
from functools import lru_cache

class Settings(BaseSettings):
    ENVIRONMENT: str = "development"
    LOG_LEVEL: str = "INFO"
    
    # MongoDB Atlas Settings
    MONGODB_URI: str = "mongodb://localhost:27017/career_agent"
    MONGODB_DB_NAME: str = "career_agent"

    # AWS Settings
    AWS_REGION: str = "us-east-1"
    S3_BUCKET_NAME: str = "career-agent-artifacts"
    
    # Bedrock Model Settings
    BEDROCK_MODEL_ID: str = "anthropic.claude-3-5-sonnet-20240620-v1:0"
    BEDROCK_HAIKU_MODEL_ID: str = "anthropic.claude-3-haiku-20240307-v1:0"

    # SQS Queue Names
    SQS_JOB_SCORING_QUEUE_URL: str = ""
    SQS_CV_GENERATION_QUEUE_URL: str = ""
    SQS_BROWSER_APP_QUEUE_URL: str = ""
    SQS_REVIEW_QUEUE_URL: str = ""
    SQS_JOB_DISCOVERY_QUEUE_URL: str = ""

    # Auth settings
    JWT_SECRET: str = "change-me-in-production-use-openssl-rand-hex-32"
    JWT_ALGORITHM: str = "HS256"
    ACCESS_TOKEN_EXPIRE_MINUTES: int = 15
    REFRESH_TOKEN_EXPIRE_DAYS: int = 7

    # Resend email
    RESEND_API_KEY: str = ""
    RESEND_FROM_EMAIL: str = "noreply@careerAgent.app"
    FRONTEND_URL: str = "http://localhost:3000"

    # Phase 3: Discovery settings
    # JSON array string of discovery source configs.
    # Example: '[{"source":"greenhouse","board_token":"stripe"},{"source":"lever","company_id":"notion"}]'
    DISCOVERY_CONFIGS: str = "[]"
    # Comma-separated search terms for keyword filtering (informational; applied post-discovery)
    DISCOVERY_SEARCH_TERMS: str = "Software Engineer,Backend Engineer,Senior Engineer"
    # Comma-separated target locations (informational; used for location match scoring)
    DISCOVERY_LOCATIONS: str = "Remote,United States"
    # Maximum number of new jobs to store per discovery run
    DISCOVERY_MAX_JOBS_PER_RUN: int = 200

    # Phase 6: Search-based discovery
    SERPAPI_KEY: str = ""
    GOOGLE_CSE_KEY: str = ""
    GOOGLE_CSE_ID: str = ""
    PLAYWRIGHT_HEADLESS: bool = True

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore"
    )

@lru_cache()
def get_settings() -> Settings:
    return Settings()
