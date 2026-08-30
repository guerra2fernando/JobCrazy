"""
CareerAgent API — Browser Session & Review Models (Phase 6)

Rich Pydantic v2 models for the MongoDB `browser_sessions` and `review_items` collections.
Supports Playwright browser automation logging, form field semantic classifications,
and Never-Guess user review queue items.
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

class BrowserState(str, Enum):
    OPENED = "OPENED"
    FORM_ANALYSIS = "FORM_ANALYSIS"
    FORM_FILLING = "FORM_FILLING"
    DOCUMENT_UPLOAD = "DOCUMENT_UPLOAD"
    VALIDATION = "VALIDATION"
    NEEDS_ATTENTION = "NEEDS_ATTENTION"
    SUBMITTED = "SUBMITTED"
    FAILED = "FAILED"


class SemanticFieldType(str, Enum):
    FIRST_NAME = "first_name"
    LAST_NAME = "last_name"
    EMAIL = "email"
    PHONE = "phone"
    LOCATION = "location"
    RESUME_UPLOAD = "resume_upload"
    COVER_LETTER_UPLOAD = "cover_letter_upload"
    LINKEDIN_URL = "linkedin_url"
    PORTFOLIO_URL = "portfolio_url"
    WORK_AUTHORIZATION = "work_authorization"
    SPONSORSHIP = "sponsorship"
    SALARY_EXPECTATION = "salary_expectation"
    CUSTOM_QUESTION = "custom_question"


# ---------------------------------------------------------------------------
# Sub-models
# ---------------------------------------------------------------------------

class FormField(BaseModel):
    """Parsed DOM form input metadata."""
    model_config = ConfigDict(populate_by_name=True)

    field_id: str = Field(..., description="DOM id, name, or generated selector")
    label: str = Field(..., description="Extracted label text or aria-label")
    name: str = Field("", description="HTML input name attribute")
    semantic_type: SemanticFieldType = Field(SemanticFieldType.CUSTOM_QUESTION, description="Classified semantic type")
    value: Optional[str] = Field(None, description="Resolved value to fill")
    confidence: float = Field(1.0, ge=0.0, le=1.0, description="Interpreter confidence score")
    requires_review: bool = Field(False, description="True if Never-Guess triggered UNKNOWN_ANSWER")


class BrowserActionLog(BaseModel):
    """Single step log entry during browser execution."""
    model_config = ConfigDict(populate_by_name=True)

    step_name: str = Field(..., description="Name of execution step")
    state: BrowserState = Field(..., description="State machine state")
    timestamp: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    message: str = Field(..., description="Human readable description of action taken")
    screenshot_s3_key: Optional[str] = Field(None, description="S3 or local path to step screenshot")


# ---------------------------------------------------------------------------
# MongoDB Document Models
# ---------------------------------------------------------------------------

class BrowserSessionDocument(BaseModel):
    """
    MongoDB `browser_sessions` collection document.
    Stores step logs, form fields, screenshots, and state transitions.
    """
    model_config = ConfigDict(
        populate_by_name=True,
        arbitrary_types_allowed=True,
        json_encoders={ObjectId: str},
    )

    id: Optional[PyObjectId] = Field(None, alias="_id", description="MongoDB ObjectId")

    application_id: str = Field(..., description="Associated application ObjectId string")
    job_id: str = Field(..., description="Associated job ObjectId string")

    current_state: BrowserState = Field(BrowserState.OPENED, description="Current execution state")

    fields: List[FormField] = Field(default_factory=list, description="Classified DOM form fields")
    action_logs: List[BrowserActionLog] = Field(default_factory=list, description="Audit action logs")
    screenshots_s3: List[str] = Field(default_factory=list, description="Paths to captured screenshots")

    error_message: Optional[str] = Field(None, description="Error trace if execution failed")

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))


class ReviewItemDocument(BaseModel):
    """
    MongoDB `review_items` collection document.
    Created when the Never-Guess policy pauses form filling on an unknown question.
    """
    model_config = ConfigDict(
        populate_by_name=True,
        arbitrary_types_allowed=True,
        json_encoders={ObjectId: str},
    )

    id: Optional[PyObjectId] = Field(None, alias="_id", description="MongoDB ObjectId")

    application_id: str = Field(..., description="Associated application ObjectId string")
    job_id: str = Field(..., description="Associated job ObjectId string")
    user_id: str = Field("", description="Owner user ID — required for review queue scoping")

    question_text: str = Field(..., description="Unanswered question prompt text")
    question_context: Optional[str] = Field(None, description="Input type, options, or nearby DOM context")
    screenshot_s3: Optional[str] = Field(None, description="Path to captured screenshot at time of pause")

    status: str = Field("UNKNOWN_ANSWER", description="UNKNOWN_ANSWER | RESOLVED | SKIPPED")
    user_answer: Optional[str] = Field(None, description="Candidate provided answer string")

    created_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))
