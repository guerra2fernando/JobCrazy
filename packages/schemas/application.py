from enum import Enum
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field

class ApplicationStage(str, Enum):
    SCORED = "SCORED"
    CV_GENERATING = "CV_GENERATING"
    CV_GENERATED = "CV_GENERATED"
    FACT_CHECKING = "FACT_CHECKING"
    FACT_CHECK_FAILED = "FACT_CHECK_FAILED"
    NEEDS_REVIEW = "NEEDS_REVIEW"
    READY_TO_SUBMIT = "READY_TO_SUBMIT"
    SUBMITTING = "SUBMITTING"
    SUBMITTED = "SUBMITTED"
    FAILED = "FAILED"

class FactCheckResult(BaseModel):
    passed: bool
    flagged_hallucinations: List[str] = Field(default_factory=list)
    verified_claims_count: int = 0
    confidence_score: float = 1.0
    reasoning: str = ""

class Application(BaseModel):
    id: str
    job_id: str
    job_hash: str
    user_id: str
    stage: ApplicationStage = ApplicationStage.SCORED
    tailored_cv_markdown: Optional[str] = None
    tailored_cv_s3_key: Optional[str] = None
    cover_letter_text: Optional[str] = None
    fact_check_result: Optional[FactCheckResult] = None
    retry_count: int = 0
    max_retries: int = 3
    screenshot_s3_keys: List[str] = Field(default_factory=list)
    created_at: str
    updated_at: str
