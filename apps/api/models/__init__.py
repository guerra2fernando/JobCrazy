"""
CareerAgent API — Pydantic v2 Models (MongoDB Layer)

These models add MongoDB-specific behavior on top of the shared packages/schemas,
including PyObjectId handling, field aliases, and Fact Integrity Rule validators.
"""

from apps.api.models.profile import (
    PyObjectId,
    Achievement,
    WorkExperience,
    Education,
    Certification,
    WorkAuthorization,
    CandidatePreferences,
    UserProfileDocument,
)
from apps.api.models.job import (
    JobDocument,
    JobCompany,
    JobTitle,
    JobLocation,
    JobCompensation,
    JobStatus,
    JobSource,
    PayPeriod,
    JobListResponse,
    DiscoveryResult,
)
from apps.api.models.score import (
    JobScoreDocument,
    ScoreBreakdown,
    ScoringRecommendation,
    ScoreBatchResult,
)
from apps.api.models.application import (
    ApplicationDocument,
    ApplicationStatus,
    FactCheckResultDocument,
    CvVersion,
    CoverLetter,
    ApplicationListResponse,
)
from apps.api.models.browser import (
    BrowserSessionDocument,
    ReviewItemDocument,
    BrowserState,
    SemanticFieldType,
    FormField,
    BrowserActionLog,
)

__all__ = [
    # Profile models
    "PyObjectId",
    "Achievement",
    "WorkExperience",
    "Education",
    "Certification",
    "WorkAuthorization",
    "CandidatePreferences",
    "UserProfileDocument",
    # Job models
    "JobDocument",
    "JobCompany",
    "JobTitle",
    "JobLocation",
    "JobCompensation",
    "JobStatus",
    "JobSource",
    "PayPeriod",
    "JobListResponse",
    "DiscoveryResult",
    # Score models
    "JobScoreDocument",
    "ScoreBreakdown",
    "ScoringRecommendation",
    "ScoreBatchResult",
    # Application models
    "ApplicationDocument",
    "ApplicationStatus",
    "FactCheckResultDocument",
    "CvVersion",
    "CoverLetter",
    "ApplicationListResponse",
    # Browser models
    "BrowserSessionDocument",
    "ReviewItemDocument",
    "BrowserState",
    "SemanticFieldType",
    "FormField",
    "BrowserActionLog",
]



