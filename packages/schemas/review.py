from enum import Enum
from typing import Optional, List, Dict, Any
from pydantic import BaseModel, Field

class QuestionStatus(str, Enum):
    UNKNOWN_ANSWER = "UNKNOWN_ANSWER"
    RESOLVED = "RESOLVED"
    SKIPPED = "SKIPPED"

class ReviewItem(BaseModel):
    id: str
    application_id: str
    job_id: str
    company: str
    job_title: str
    question_text: str
    question_context: Optional[str] = None
    field_type: str = "text"  # text, select, radio, checkbox, file
    status: QuestionStatus = QuestionStatus.UNKNOWN_ANSWER
    user_provided_answer: Optional[str] = None
    remember_for_future: bool = True  # Save into profile custom_qa_facts if True
    created_at: str
    resolved_at: Optional[str] = None
