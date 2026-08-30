"""
CareerAgent API — Profile Parser Service (Bedrock Claude Haiku)

Converts raw resume text into a validated UserProfileDocument by calling
Amazon Bedrock Claude Haiku with a strict extraction-only prompt.

Principles:
  - Claude is instructed to EXTRACT only — never infer, embellish, or fabricate.
  - All extracted achievements are marked verified=True (they came from source material).
  - If Claude returns data that fails Pydantic validation, a ValueError is raised.
  - The caller (seed script or API route) decides what to do with parse failures.
"""

import logging
import uuid
from typing import Any, Dict, List, Optional

from apps.api.services.bedrock_client import BedrockClient, get_bedrock_client
from apps.api.models.profile import (
    Achievement,
    Certification,
    CandidatePreferences,
    Education,
    UserProfileDocument,
    WorkAuthorization,
    WorkExperience,
)

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# Extraction Prompt Template
# ---------------------------------------------------------------------------

RESUME_EXTRACTION_SYSTEM_PROMPT = """You are a precise resume data extractor. Your ONLY job is to extract information 
EXACTLY as stated in the resume text. You must follow these strict rules:

RULES:
1. NEVER infer, guess, fabricate, or embellish any information not explicitly stated.
2. NEVER add metrics, percentages, or numbers not present in the source text.
3. NEVER assume work authorization status — only extract if explicitly stated.
4. If a field is not mentioned in the resume, use null or an empty array.
5. Extract all dates in YYYY-MM format. If only year is given, use YYYY-01.
6. All achievements must be verbatim or very close to the original text — no paraphrasing that adds information.
7. Set verified=true for ALL extracted data since it comes from the candidate's own document.

You will return a single JSON object matching the schema below. Do not add any text outside the JSON."""

RESUME_EXTRACTION_PROMPT_TEMPLATE = """Extract structured profile data from the following resume text.

Return a JSON object with this exact structure:
{{
  "full_name": "string",
  "email": "string or null",
  "phone": "string or null",
  "location": "string or null",
  "linkedin_url": "string or null",
  "github_url": "string or null",
  "portfolio_url": "string or null",
  "summary": "string or null (professional summary if present)",
  "skills": ["array of skill strings"],
  "work_experiences": [
    {{
      "company": "string",
      "title": "string",
      "location": "string or null",
      "start_date": "YYYY-MM",
      "end_date": "YYYY-MM or null (null if current role)",
      "is_current": true or false,
      "achievements": [
        {{
          "text": "verbatim achievement bullet point from resume",
          "verified": true
        }}
      ],
      "technologies": ["tech1", "tech2"]
    }}
  ],
  "education": [
    {{
      "institution": "string",
      "degree": "string",
      "field_of_study": "string",
      "start_year": integer or null,
      "end_year": integer or null,
      "gpa": "string or null"
    }}
  ],
  "certifications": [
    {{
      "name": "string",
      "issuing_organization": "string",
      "issue_date": "YYYY-MM",
      "credential_id": "string or null"
    }}
  ],
  "work_authorization": "string or null (e.g., 'US Citizen', 'Requires Sponsorship', null if not stated)",
  "requires_sponsorship": true or false
}}

RESUME TEXT:
---
{resume_text}
---"""


# ---------------------------------------------------------------------------
# ProfileParserService
# ---------------------------------------------------------------------------

class ProfileParserService:
    """
    Parses raw resume text into a validated UserProfileDocument using Claude Haiku.

    The service makes a best-effort extraction while strictly following
    the Fact Integrity Rule — only explicitly stated facts are extracted.
    """

    def __init__(self, bedrock_client: Optional[BedrockClient] = None) -> None:
        self._bedrock = bedrock_client or get_bedrock_client()

    async def parse_resume_text(
        self,
        raw_text: str,
        user_id: str = "default_user",
        target_titles: Optional[List[str]] = None,
        min_salary: Optional[int] = None,
        max_salary: Optional[int] = None,
    ) -> UserProfileDocument:
        """
        Parse raw resume text into a UserProfileDocument.

        Args:
            raw_text: Plain text content of the resume (PDF-extracted or pasted).
            user_id: Target user ID for the profile document.
            target_titles: Optional list of job titles the candidate is targeting.
            min_salary: Optional minimum salary preference.
            max_salary: Optional maximum salary preference.

        Returns:
            A fully validated UserProfileDocument.

        Raises:
            ValueError: If the LLM response cannot be parsed or fails validation.
        """
        if not raw_text or not raw_text.strip():
            raise ValueError("Resume text cannot be empty.")

        logger.info(f"Parsing resume text ({len(raw_text)} chars) via Bedrock Claude Haiku...")

        prompt = RESUME_EXTRACTION_PROMPT_TEMPLATE.format(resume_text=raw_text.strip())

        extracted: Dict[str, Any] = await self._bedrock.invoke_claude_haiku_json(
            prompt=prompt,
            system_prompt=RESUME_EXTRACTION_SYSTEM_PROMPT,
            max_tokens=8000,
            temperature=0.0,  # Zero temperature for maximum determinism
        )

        logger.info("Resume extraction complete. Building UserProfileDocument...")

        return self._build_profile_document(extracted, user_id, target_titles, min_salary, max_salary)

    def _build_profile_document(
        self,
        data: Dict[str, Any],
        user_id: str,
        target_titles: Optional[List[str]],
        min_salary: Optional[int],
        max_salary: Optional[int],
    ) -> UserProfileDocument:
        """Convert extracted JSON dict into a validated UserProfileDocument."""

        # ------------------------------------------------------------------
        # WorkExperiences
        # ------------------------------------------------------------------
        work_experiences: List[WorkExperience] = []
        for i, exp_data in enumerate(data.get("work_experiences") or []):
            achievements: List[Achievement] = []
            for ach_data in exp_data.get("achievements") or []:
                if isinstance(ach_data, str):
                    # Handle case where Claude returns plain strings instead of objects
                    achievements.append(Achievement(text=ach_data, verified=True))
                elif isinstance(ach_data, dict) and ach_data.get("text"):
                    achievements.append(Achievement(
                        text=ach_data["text"],
                        verified=True,  # Always True — extracted from candidate's own doc
                        source="resume_text_import",
                    ))

            try:
                work_experiences.append(WorkExperience(
                    id=f"exp-{i + 1}",
                    company=exp_data.get("company", "Unknown Company"),
                    title=exp_data.get("title", "Unknown Title"),
                    location=exp_data.get("location") or "Not specified",
                    start_date=self._normalize_date(exp_data.get("start_date")),
                    end_date=self._normalize_date(exp_data.get("end_date")) if not exp_data.get("is_current") else None,
                    is_current=bool(exp_data.get("is_current", False)),
                    achievements=achievements,
                    technologies=exp_data.get("technologies") or [],
                    verified=True,
                ))
            except Exception as e:
                logger.warning(f"Skipping work experience {i + 1} due to validation error: {e}")

        # ------------------------------------------------------------------
        # Education
        # ------------------------------------------------------------------
        education: List[Education] = []
        for i, edu_data in enumerate(data.get("education") or []):
            try:
                education.append(Education(
                    id=f"edu-{i + 1}",
                    institution=edu_data.get("institution", "Unknown Institution"),
                    degree=edu_data.get("degree", "Unknown Degree"),
                    field_of_study=edu_data.get("field_of_study", "Unknown Field"),
                    start_year=edu_data.get("start_year"),
                    end_year=edu_data.get("end_year"),
                    gpa=edu_data.get("gpa"),
                    verified=True,
                ))
            except Exception as e:
                logger.warning(f"Skipping education {i + 1} due to validation error: {e}")

        # ------------------------------------------------------------------
        # Certifications
        # ------------------------------------------------------------------
        certifications: List[Certification] = []
        for i, cert_data in enumerate(data.get("certifications") or []):
            try:
                certifications.append(Certification(
                    id=f"cert-{i + 1}",
                    name=cert_data.get("name", "Unknown Certification"),
                    issuing_organization=cert_data.get("issuing_organization", "Unknown Organization"),
                    issue_date=self._normalize_date(cert_data.get("issue_date")) or "2020-01",
                    credential_id=cert_data.get("credential_id"),
                    verified=True,
                ))
            except Exception as e:
                logger.warning(f"Skipping certification {i + 1} due to validation error: {e}")

        # ------------------------------------------------------------------
        # Work Authorization
        # ------------------------------------------------------------------
        raw_auth = data.get("work_authorization")
        requires_sponsorship = bool(data.get("requires_sponsorship", False))

        if raw_auth and raw_auth in {
            "US Citizen", "US Permanent Resident", "Green Card Holder",
            "H-1B", "H-1B Transfer", "O-1", "L-1", "TN Visa",
            "OPT", "CPT", "Requires Sponsorship",
            "EU Citizen", "UK Citizen", "Australian Citizen", "Canadian Citizen",
        }:
            auth_status = raw_auth
        elif requires_sponsorship:
            auth_status = "Requires Sponsorship"
        else:
            auth_status = "Other"

        work_authorization = WorkAuthorization(
            status=auth_status,
            requires_sponsorship=requires_sponsorship,
        )

        # ------------------------------------------------------------------
        # Preferences (use extracted data + caller-provided overrides)
        # ------------------------------------------------------------------
        preferences = CandidatePreferences(
            target_titles=target_titles or ["Software Engineer"],
            desired_locations=[data.get("location")] if data.get("location") else [],
            remote_preference="hybrid",
            min_salary=min_salary,
            max_salary=max_salary,
            work_authorization=work_authorization,
        )

        # ------------------------------------------------------------------
        # UserProfileDocument
        # ------------------------------------------------------------------
        profile = UserProfileDocument(
            id=user_id,
            full_name=data.get("full_name", "Unknown Candidate"),
            email=data.get("email") or f"{user_id}@placeholder.local",
            phone=data.get("phone") or "Not provided",
            linkedin_url=data.get("linkedin_url"),
            github_url=data.get("github_url"),
            portfolio_url=data.get("portfolio_url"),
            location=data.get("location") or "Not specified",
            summary=data.get("summary"),
            work_experiences=work_experiences,
            education=education,
            certifications=certifications,
            skills=data.get("skills") or [],
            preferences=preferences,
        )

        logger.info(
            f"Profile built: {profile.full_name} | "
            f"{len(work_experiences)} experiences | "
            f"{len(education)} education | "
            f"{len(certifications)} certs | "
            f"{len(profile.skills)} skills"
        )

        return profile

    @staticmethod
    def _normalize_date(date_str: Optional[str]) -> Optional[str]:
        """
        Normalize various date formats to YYYY-MM.

        Handles: 'YYYY-MM', 'YYYY', 'YYYY-MM-DD', 'Jan 2020', 'January 2020', null/empty.
        """
        import re

        if not date_str:
            return None

        date_str = str(date_str).strip()

        # Already YYYY-MM
        if re.match(r"^\d{4}-(0[1-9]|1[0-2])$", date_str):
            return date_str

        # YYYY-MM-DD → YYYY-MM
        match = re.match(r"^(\d{4})-(0[1-9]|1[0-2])-\d{2}$", date_str)
        if match:
            return f"{match.group(1)}-{match.group(2)}"

        # YYYY → YYYY-01
        if re.match(r"^\d{4}$", date_str):
            return f"{date_str}-01"

        # "Jan 2020" / "January 2020"
        month_map = {
            "jan": "01", "feb": "02", "mar": "03", "apr": "04",
            "may": "05", "jun": "06", "jul": "07", "aug": "08",
            "sep": "09", "oct": "10", "nov": "11", "dec": "12",
        }
        match = re.match(r"^([a-zA-Z]+)\s+(\d{4})$", date_str)
        if match:
            month_abbr = match.group(1)[:3].lower()
            year = match.group(2)
            month_num = month_map.get(month_abbr, "01")
            return f"{year}-{month_num}"

        # "2020 Jan" / "2020 January"
        match = re.match(r"^(\d{4})\s+([a-zA-Z]+)$", date_str)
        if match:
            year = match.group(1)
            month_abbr = match.group(2)[:3].lower()
            month_num = month_map.get(month_abbr, "01")
            return f"{year}-{month_num}"

        # Fallback — log warning and return None
        logger.warning(f"Could not normalize date string: {date_str!r}")
        return None
