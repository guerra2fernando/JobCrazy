"""
CareerAgent API — Job Document Models (Phase 3)

Rich Pydantic v2 models for the MongoDB `jobs` collection.
Mirrors the master spec schema with proper enums, sub-models, and
MongoDB _id / id alias handling via PyObjectId.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from enum import Enum
from typing import Any, Dict, List, Optional

from bson import ObjectId
from pydantic import BaseModel, ConfigDict, Field, field_validator

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# PyObjectId helper (shared pattern with profile models)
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

class JobStatus(str, Enum):
    DISCOVERED = "DISCOVERED"
    SCORED = "SCORED"
    PREPARED = "PREPARED"
    APPLIED = "APPLIED"
    SKIPPED = "SKIPPED"
    REJECTED = "REJECTED"


class JobSource(str, Enum):
    GREENHOUSE = "greenhouse"
    LEVER = "lever"
    ASHBY = "ashby"
    LINKEDIN = "linkedin"
    INDEED = "indeed"
    DIRECT = "direct"


class PayPeriod(str, Enum):
    YEARLY = "yearly"
    HOURLY = "hourly"


# ---------------------------------------------------------------------------
# Sub-models
# ---------------------------------------------------------------------------

class JobCompany(BaseModel):
    """Normalized company information."""
    model_config = ConfigDict(populate_by_name=True)

    name: str = Field(..., description="Raw company name as returned by the source")
    normalized_name: str = Field(..., description="Lowercase, alphanumeric-only company name for indexing")
    domain: Optional[str] = Field(None, description="Company website domain, e.g. 'stripe.com'")
    description: Optional[str] = Field(None, description="Short company description from the job board")
    industry: Optional[str] = Field(None, description="Industry vertical, e.g. 'Fintech'")


class JobTitle(BaseModel):
    """Normalized job title pair."""
    model_config = ConfigDict(populate_by_name=True)

    raw: str = Field(..., description="Original job title as posted")
    normalized: str = Field(..., description="Lowercase, cleaned title for compound index")


class JobLocation(BaseModel):
    """Parsed location breakdown."""
    model_config = ConfigDict(populate_by_name=True)

    raw: str = Field(..., description="Location string as returned by source")
    city: Optional[str] = None
    state: Optional[str] = None
    country: Optional[str] = None
    is_remote: bool = False


class JobCompensation(BaseModel):
    """Salary/compensation details when available."""
    model_config = ConfigDict(populate_by_name=True)

    salary_min: Optional[float] = None
    salary_max: Optional[float] = None
    currency: str = "USD"
    pay_period: PayPeriod = PayPeriod.YEARLY


# ---------------------------------------------------------------------------
# Top-level Job Document
# ---------------------------------------------------------------------------

class JobDocument(BaseModel):
    """
    MongoDB `jobs` collection document.

    Maps to the master architecture schema with proper alias support for
    MongoDB `_id` ↔ Python `id`.
    """
    model_config = ConfigDict(
        populate_by_name=True,
        arbitrary_types_allowed=True,
        json_encoders={ObjectId: str},
    )

    id: Optional[PyObjectId] = Field(None, alias="_id", description="MongoDB ObjectId")

    # Deduplication
    job_hash: str = Field(
        ...,
        description="SHA-256 of normalized company:title:location. Unique index in MongoDB.",
    )

    # Source metadata
    source: JobSource = Field(..., description="Platform the job was discovered from")
    source_job_id: Optional[str] = Field(None, description="Native ID from the source platform")
    url: str = Field(..., description="Direct application / job posting URL")

    # Structured fields
    company: JobCompany
    title: JobTitle
    location: JobLocation
    compensation: Optional[JobCompensation] = None

    # Content
    description: str = Field(..., description="Full job description text")
    requirements: List[str] = Field(default_factory=list, description="Parsed hard requirements list")

    # Lifecycle timestamps
    posted_at: Optional[datetime] = Field(None, description="When the job was originally posted")
    discovered_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
        description="When CareerAgent first found this job",
    )

    # S3 reference for raw HTML/content backup
    raw_content_s3_key: Optional[str] = Field(
        None,
        description="S3 key where the raw job page HTML is stored",
    )

    # Status
    status: JobStatus = Field(JobStatus.DISCOVERED, description="Current pipeline status")

    created_at: datetime = Field(
        default_factory=lambda: datetime.now(timezone.utc),
    )

    @field_validator("job_hash")
    @classmethod
    def hash_must_be_64_chars(cls, v: str) -> str:
        if len(v) != 64:
            raise ValueError(f"job_hash must be a 64-character SHA-256 hex string, got length {len(v)}")
        return v


# ---------------------------------------------------------------------------
# API request / response models
# ---------------------------------------------------------------------------

class JobListResponse(BaseModel):
    """Paginated jobs list response."""
    jobs: List[JobDocument]
    total: int
    page: int
    page_size: int
    has_more: bool


class DiscoveryResult(BaseModel):
    """Result summary returned by JobDiscoveryService.discover_and_store()."""
    total_fetched: int = 0
    new_jobs: int = 0
    duplicates_skipped: int = 0
    errors: int = 0
    new_job_ids: List[str] = Field(default_factory=list)
    error_details: List[str] = Field(default_factory=list)
