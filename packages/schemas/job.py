import hashlib
import re
from typing import List, Optional, Dict, Any
from pydantic import BaseModel, Field, datetime_parse

def compute_job_hash(company: str, title: str, location: str) -> str:
    """
    Rule 4 Safeguard: SHA-256 Deduplication Hash on normalized (company + title + location).
    Normalizes text by converting to lowercase, stripping whitespace, and removing special characters.
    """
    def normalize(text: str) -> str:
        text = text.lower().strip()
        return re.sub(r'[^a-z0-9]', '', text)

    raw_key = f"{normalize(company)}:{normalize(title)}:{normalize(location)}"
    return hashlib.sha256(raw_key.encode('utf-8')).hexdigest()

class JobPosting(BaseModel):
    id: str
    job_hash: str  # SHA-256 computed deduplication key
    source_platform: str  # e.g., "LinkedIn", "Indeed", "Greenhouse", "Lever"
    url: str
    company: str
    title: str
    location: str
    is_remote: bool = False
    description_text: str
    requirements: List[str] = Field(default_factory=list)
    salary_range: Optional[str] = None
    scraped_at: str
    status: str = "SCRAPED"  # SCRAPED, SCORED, QUEUED, APPLIED, REJECTED
    match_score: Optional[float] = None
    score_reasons: List[str] = Field(default_factory=list)
