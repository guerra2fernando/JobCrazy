"""
CareerAgent Schema Definitions
"""
from .profile import UserProfile, WorkExperience, Education, Certification, CandidatePreferences
from .job import JobPosting, compute_job_hash
from .application import Application, ApplicationStage, FactCheckResult
from .review import ReviewItem, QuestionStatus

__all__ = [
    "UserProfile",
    "WorkExperience",
    "Education",
    "Certification",
    "CandidatePreferences",
    "JobPosting",
    "compute_job_hash",
    "Application",
    "ApplicationStage",
    "FactCheckResult",
    "ReviewItem",
    "QuestionStatus",
]
