"""
CareerAgent API — Job Score Document Models (Phase 4)

Rich Pydantic v2 models for the MongoDB `job_scores` collection.
Matches the master architecture spec schema with proper PyObjectId handling,
dimension breakdowns, and scoring recommendation enums.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from bson import ObjectId
from pydantic import BaseModel, ConfigDict, Field

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# PyObjectId helper
# ---------------------------------------------------------------------------

class PyObjectId(str):
    """Custom type for MongoDB ObjectId ↔ Python str serialization."""

    @classmethod
    def __get_validators__(cls):
        yield cls.validate

    @classmethod
    def validate(cls, v: Any) -> str:
        if isinstance(v, ObjectId):
            return str(v)
        if isinstance(v, str):
            if not ObjectId.is_valid(v):
                raise ValueError(f"Invalid ObjectId: {v!r}")
            return v
        raise ValueError(f"Cannot coerce {type(v)} to ObjectId")

    @classmethod
    def __get_pydantic_core_schema__(cls, source_type: Any, handler: Any):
        from pydantic_core import core_schema
        return core_schema.no_info_plain_validator_function(
            cls.validate,
            serialization=core_schema.to_string_ser_schema(),
        )


# ---------------------------------------------------------------------------
# Enums & Sub-models
# ---------------------------------------------------------------------------

class ScoringRecommendation(str, Enum):
    AUTO_APPLY = "AUTO_APPLY"
    REVIEW = "REVIEW"
    SKIP = "SKIP"


class ScoreBreakdown(BaseModel):
    """Match breakdown across key candidate-job evaluation dimensions (0.0 - 1.0)."""
    model_config = ConfigDict(populate_by_name=True)

    skill_match: float = Field(..., ge=0.0, le=1.0, description="Technical and soft skills alignment")
    experience_match: float = Field(..., ge=0.0, le=1.0, description="Domain experience & total years alignment")
    seniority_match: float = Field(..., ge=0.0, le=1.0, description="Seniority and role level alignment")
    industry_match: float = Field(..., ge=0.0, le=1.0, description="Industry sector alignment")
    location_match: float = Field(..., ge=0.0, le=1.0, description="Location & remote preference alignment")
    salary_match: float = Field(..., ge=0.0, le=1.0, description="Compensation target alignment")


# ---------------------------------------------------------------------------
# MongoDB Document Model: job_scores
# ---------------------------------------------------------------------------

class JobScoreDocument(BaseModel):
    """
    MongoDB `job_scores` collection document.

    Stores AI scoring analysis for a job against a user profile.
    """
    model_config = ConfigDict(
        populate_by_name=True,
        arbitrary_types_allowed=True,
        json_encoders={ObjectId: str},
    )

    id: Optional[PyObjectId] = Field(None, alias="_id", description="MongoDB ObjectId")

    job_id: str = Field(..., description="MongoDB ObjectId string of the evaluated job document")
    profile_id: Optional[str] = Field(None, description="ID of the user profile used for evaluation")

    overall_score: int = Field(..., ge=0, le=100, description="Overall match score (0-100)")
    interview_probability: float = Field(..., ge=0.0, le=1.0, description="Estimated probability of securing an interview")

    breakdown: ScoreBreakdown = Field(..., description="Dimension-by-dimension match score breakdown")

    reasons: List[str] = Field(default_factory=list, description="Key points of alignment & strengths")
    missing_requirements: List[str] = Field(default_factory=list, description="Job requirements missing in profile")
    red_flags: List[str] = Field(default_factory=list, description="Critical incompatibilities or warning signs")

    recommendation: ScoringRecommendation = Field(..., description="Action decision: AUTO_APPLY | REVIEW | SKIP")
    model_used: str = Field("anthropic.claude-3-haiku-20240307-v1:0", description="LLM model ID or method used")

    scored_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Timestamp when scoring was executed",
    )
    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )


# ---------------------------------------------------------------------------
# API Response Models
# ---------------------------------------------------------------------------

class ScoreBatchResult(BaseModel):
    """Summary of batch job scoring invocation."""
    total_jobs: int = 0
    scored_count: int = 0
    auto_apply_count: int = 0
    review_count: int = 0
    skipped_count: int = 0
    errors_count: int = 0
    scored_job_ids: List[str] = Field(default_factory=list)
    error_details: List[str] = Field(default_factory=list)
