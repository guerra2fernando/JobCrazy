from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, EmailStr

class WorkExperience(BaseModel):
    id: str
    company: str
    title: str
    location: str
    start_date: str
    end_date: Optional[str] = None  # None if current position
    is_current: bool = False
    bullet_points: List[str] = Field(default_factory=list)
    technologies: List[str] = Field(default_factory=list)
    verified: bool = True  # Rule 1 safeguard flag

class Education(BaseModel):
    id: str
    institution: str
    degree: str
    field_of_study: str
    start_year: int
    end_year: Optional[int] = None
    gpa: Optional[str] = None
    verified: bool = True

class Certification(BaseModel):
    id: str
    name: str
    issuing_organization: str
    issue_date: str
    credential_id: Optional[str] = None
    verified: bool = True

class CandidatePreferences(BaseModel):
    target_titles: List[str]
    desired_locations: List[str]
    remote_only: bool = False
    min_salary: Optional[int] = None
    max_salary: Optional[int] = None
    target_industries: List[str] = Field(default_factory=list)
    work_authorization: str  # e.g., "US Citizen", "Green Card", "Requires Sponsorship"

class UserProfile(BaseModel):
    id: str = "default_user"
    full_name: str
    email: EmailStr
    phone: str
    linkedin_url: Optional[str] = None
    github_url: Optional[str] = None
    portfolio_url: Optional[str] = None
    location: str
    work_experiences: List[WorkExperience] = Field(default_factory=list)
    education: List[Education] = Field(default_factory=list)
    certifications: List[Certification] = Field(default_factory=list)
    skills: List[str] = Field(default_factory=list)
    preferences: CandidatePreferences
    custom_qa_facts: Dict[str, str] = Field(default_factory=dict)  # Verified answers to custom portal questions
