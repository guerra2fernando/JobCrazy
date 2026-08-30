"""
CareerAgent API — Application Document Models (Phase 5)

Rich Pydantic v2 models for the MongoDB `applications` collection.
Matches the master architecture spec schema with PyObjectId handling,
Fact Integrity result tracking, and CV versioning.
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
# Enums
# ---------------------------------------------------------------------------

class ApplicationStatus(str, Enum):
    QUEUED = "QUEUED"
    TAILORING = "TAILORING"
    VALIDATING = "VALIDATING"
    PREPARED = "PREPARED"
    NEEDS_ATTENTION = "NEEDS_ATTENTION"
    SUBMITTED = "SUBMITTED"
    FAILED = "FAILED"


# ---------------------------------------------------------------------------
# Sub-models
# ---------------------------------------------------------------------------

class FactCheckResultDocument(BaseModel):
    """Result returned by the dual-stage Fact Checker model."""
    model_config = ConfigDict(populate_by_name=True)

    passed: bool = Field(..., description="Whether the tailored CV passed fact-checking without hallucinations")
    flagged_hallucinations: List[str] = Field(default_factory=list, description="List of unverified claims or hallucinations found")
    verified_claims_count: int = Field(0, description="Total verified achievements or claims confirmed")
    confidence_score: float = Field(1.0, ge=0.0, le=1.0, description="Fact checker confidence score")
    reasoning: str = Field("", description="Explanatory notes from the audit run")
    validated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="Timestamp of validation run",
    )


class CvVersion(BaseModel):
    """Metadata and content for a tailored CV version."""
    model_config = ConfigDict(populate_by_name=True)

    version_id: str = Field(..., description="Unique version string, e.g. v1, v2")
    s3_key: Optional[str] = Field(None, description="S3 storage key for rendered PDF/markdown artifact")
    markdown_content: str = Field(..., description="Full tailored CV markdown content")
    content_hash: str = Field(..., description="SHA-256 hash of markdown content")
    emphasized_keywords: List[str] = Field(default_factory=list, description="Job keywords highlighted in CV")


class CoverLetter(BaseModel):
    """Generated tailored cover letter."""
    model_config = ConfigDict(populate_by_name=True)

    s3_key: Optional[str] = Field(None, description="S3 storage key for cover letter text/PDF")
    text: str = Field(..., description="Full text of the tailored cover letter")


# ---------------------------------------------------------------------------
# Top-level Application Document
# ---------------------------------------------------------------------------

class ApplicationDocument(BaseModel):
    """
    MongoDB `applications` collection document.

    Tracks an application lifecycle: CV tailoring, fact-checking audit,
    document storage, and browser application state.
    """
    model_config = ConfigDict(
        populate_by_name=True,
        arbitrary_types_allowed=True,
        json_encoders={ObjectId: str},
    )

    id: Optional[PyObjectId] = Field(None, alias="_id", description="MongoDB ObjectId")

    job_id: str = Field(..., description="Target job ObjectId string")
    profile_id: Optional[str] = Field(None, description="Candidate profile ID string")
    user_id: str = Field("default_user", description="User ID associated with application")

    status: ApplicationStatus = Field(ApplicationStatus.QUEUED, description="Pipeline state")

    cv_version: Optional[CvVersion] = Field(None, description="Tailored CV artifact data")
    cover_letter: Optional[CoverLetter] = Field(None, description="Tailored cover letter text")

    fact_check_result: Optional[FactCheckResultDocument] = Field(
        None,
        description="Dual-stage audit outcome",
    )

    retry_count: int = Field(0, description="Number of tailoring / fact-checking retry attempts")

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )
    updated_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )


# ---------------------------------------------------------------------------
# API Response Models
# ---------------------------------------------------------------------------

class ApplicationListResponse(BaseModel):
    """Paginated applications response."""
    applications: List[ApplicationDocument]
    total: int
    page: int
    page_size: int
    has_more: bool
