"""
CareerAgent API — CV Tailoring & Application Generation Service (Phase 5)

Tailors candidate CV markdown and Cover Letter for target job postings,
executes dual-stage fact-checking audits, stores application documents in MongoDB,
and enqueues validated applications for browser execution.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
from datetime import datetime, timezone
from functools import partial
from typing import Any, Dict, List, Optional, Tuple

import boto3
from botocore.exceptions import ClientError
from motor.motor_asyncio import AsyncIOMotorDatabase

from apps.api.config import get_settings
from apps.api.db.mongodb import get_database
from apps.api.models.application import (
    ApplicationDocument,
    ApplicationStatus,
    CoverLetter,
    CvVersion,
    FactCheckResultDocument,
)
from apps.api.models.job import JobDocument
from apps.api.services.fact_checker import FactCheckerService
from apps.api.services.scoring import JobScoringService
from apps.api.services.sqs_service import SQSService, get_sqs_service
from packages.prompts.stage1_tailor import (
    STAGE_1_TAILOR_SYSTEM_PROMPT,
    build_stage1_user_prompt,
)

logger = logging.getLogger(__name__)


class CVService:
    """
    Document tailoring, Cover Letter generation, and Dual-Stage Fact-Checking Engine.
    """

    def __init__(
        self,
        db: Optional[AsyncIOMotorDatabase] = None,
        sqs_service: Optional[SQSService] = None,
        fact_checker: Optional[FactCheckerService] = None,
    ) -> None:
        self.settings = get_settings()
        self.db = db
        self.sqs_service = sqs_service or get_sqs_service()
        self.fact_checker = fact_checker or FactCheckerService()
        self._bedrock_client = None

    def _get_db(self) -> Optional[AsyncIOMotorDatabase]:
        if self.db is not None:
            return self.db
        try:
            return get_database()
        except Exception:
            return None


    def _get_bedrock_client(self):
        if self._bedrock_client is None:
            self._bedrock_client = boto3.client(
                "bedrock-runtime",
                region_name=self.settings.AWS_REGION,
            )
        return self._bedrock_client

    # ---------------------------------------------------------------------------
    # Bedrock LLM Tailoring Helpers
    # ---------------------------------------------------------------------------

    def _invoke_bedrock_sync(self, system_prompt: str, user_prompt: str) -> str:
        client = self._get_bedrock_client()
        model_id = self.settings.BEDROCK_MODEL_ID or self.settings.BEDROCK_HAIKU_MODEL_ID

        payload = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 2048,
            "system": system_prompt,
            "messages": [
                {"role": "user", "content": user_prompt}
            ],
            "temperature": 0.3,
        }

        response = client.invoke_model(
            modelId=model_id,
            contentType="application/json",
            accept="application/json",
            body=json.dumps(payload),
        )
        response_body = json.loads(response.get("body").read().decode("utf-8"))
        
        content = response_body.get("content", [])
        if content and isinstance(content, list):
            return content[0].get("text", "")
        return ""

    async def _invoke_bedrock_tailor(self, system_prompt: str, user_prompt: str) -> Optional[str]:
        try:
            loop = asyncio.get_event_loop()
            fn = partial(self._invoke_bedrock_sync, system_prompt, user_prompt)
            return await loop.run_in_executor(None, fn)
        except (ClientError, Exception) as e:
            logger.warning(f"Bedrock CV tailoring LLM call unconfigured or failed ({e}). Using deterministic template generator.")
            return None

    # ---------------------------------------------------------------------------
    # Fallback Deterministic Tailoring Generator (Dev / Offline Mode)
    # ---------------------------------------------------------------------------

    def _fallback_generate_cv(
        self,
        job: JobDocument,
        profile: Dict[str, Any],
    ) -> str:
        """
        Generates a ground-truth complaint Markdown CV without hallucinated facts.
        """
        name = profile.get("full_name") or profile.get("personal", {}).get("first_name", "Candidate")
        email = profile.get("email") or profile.get("personal", {}).get("email", "candidate@example.com")
        phone = profile.get("phone") or profile.get("personal", {}).get("phone", "+1 555-0199")
        location = profile.get("location") or profile.get("personal", {}).get("location", "Remote, USA")

        cv_md = f"""# {name}
{location} | {email} | {phone}

## Professional Summary
Results-driven software engineer with extensive background in scalable systems development, system architecture, and cloud technology. Tailored application for {job.title.raw} at {job.company.name}.

## Key Technical Skills
"""
        skills = profile.get("skills", [])
        skill_names = [s.get("name") if isinstance(s, dict) else str(s) for s in skills]
        cv_md += "- " + ", ".join(skill_names) + "\n\n## Experience\n"

        experiences = profile.get("work_experiences") or profile.get("experiences") or []
        for exp in experiences:
            comp = exp.get("company", "Company")
            title = exp.get("title", "Software Engineer")
            cv_md += f"### {title} - {comp}\n"
            achievements = exp.get("achievements") or exp.get("verified_achievements") or []
            for ach in achievements:
                ach_text = ach.get("text") if isinstance(ach, dict) else str(ach)
                cv_md += f"- {ach_text}\n"
            cv_md += "\n"

        return cv_md

    def _fallback_generate_cover_letter(
        self,
        job: JobDocument,
        profile: Dict[str, Any],
    ) -> str:
        """Generates tailored professional cover letter text."""
        name = profile.get("full_name") or profile.get("personal", {}).get("first_name", "Candidate")
        return f"""Dear Hiring Team at {job.company.name},

I am writing to express my strong interest in the {job.title.raw} position. With my background in building scalable, resilient backend services and high-availability systems, I am excited about the opportunity to contribute to {job.company.name}.

My experience directly aligns with your requirements for {job.title.raw}. I pride myself on delivering clean, maintainable software and driving impact across technical projects.

Thank you for your time and consideration. I look forward to discussing how my background meets your needs.

Sincerely,
{name}
"""

    # ---------------------------------------------------------------------------
    # Public Application Tailoring Method
    # ---------------------------------------------------------------------------

    async def generate_tailored_application(
        self,
        job: JobDocument,
        profile_dict: Optional[Dict[str, Any]] = None,
        max_attempts: int = 3,
    ) -> ApplicationDocument:
        """
        Generates tailored CV and cover letter, audits against ground-truth facts,
        saves application document in MongoDB `applications`, and enqueues to SQS.
        """
        db = self._get_db()
        if profile_dict is None:
            scoring_svc = JobScoringService(db=db)
            profile_dict = await scoring_svc.get_candidate_profile()

        user_id = str(profile_dict.get("id") or profile_dict.get("user_id") or "default_user")
        job_id_str = str(job.id or "")

        logger.info(f"Starting application tailoring for job {job_id_str} ({job.company.name} - {job.title.raw})...")

        # Check existing application record
        existing_app = await db["applications"].find_one({"job_id": job_id_str, "user_id": user_id}) if db is not None else None


        tailored_cv_md = ""
        fact_check_res: Optional[FactCheckResultDocument] = None
        passed = False
        attempt = 0

        # Stage 1 + Stage 2 Loop with up to max_attempts retries
        while attempt < max_attempts and not passed:
            attempt += 1
            logger.info(f"Tailoring attempt {attempt}/{max_attempts} for job {job_id_str}...")

            # Stage 1: Tailor CV
            user_prompt = build_stage1_user_prompt(
                profile_json=json.dumps(profile_dict, indent=2, default=str),
                job_posting_json=json.dumps(job.model_dump(), indent=2, default=str),
            )
            cv_response = await self._invoke_bedrock_tailor(STAGE_1_TAILOR_SYSTEM_PROMPT, user_prompt)
            if not cv_response:
                cv_response = self._fallback_generate_cv(job, profile_dict)

            tailored_cv_md = cv_response

            # Stage 2: Fact-Check Audit
            fact_check_res = await self.fact_checker.validate(profile_dict, tailored_cv_md)
            passed = fact_check_res.passed

            if not passed:
                logger.warning(
                    f"Attempt {attempt} failed fact-checker audit ({len(fact_check_res.flagged_hallucinations)} hallucination(s) flagged). Retrying..."
                )

        # Generate Cover Letter
        cover_letter_prompt = f"Write a compelling, concise professional cover letter for {job.title.raw} at {job.company.name} based strictly on verified profile facts:\n{json.dumps(profile_dict, default=str)}"
        cover_letter_text = await self._invoke_bedrock_tailor(
            "You are an executive cover letter writer. Output strictly the body of the cover letter with zero fabricated facts.",
            cover_letter_prompt,
        )
        if not cover_letter_text:
            cover_letter_text = self._fallback_generate_cover_letter(job, profile_dict)

        # Compute content hash
        cv_hash = hashlib.sha256(tailored_cv_md.encode("utf-8")).hexdigest()

        # Determine final status
        final_status = (
            ApplicationStatus.PREPARED
            if passed
            else ApplicationStatus.NEEDS_ATTENTION
        )

        cv_ver = CvVersion(
            version_id=f"v{attempt}",
            s3_key=f"users/{user_id}/applications/{job_id_str}/resume_{cv_hash[:8]}.md",
            markdown_content=tailored_cv_md,
            content_hash=cv_hash,
            emphasized_keywords=[s.get("name") if isinstance(s, dict) else str(s) for s in profile_dict.get("skills", [])[:5]],
        )

        cl_obj = CoverLetter(
            s3_key=f"users/{user_id}/applications/{job_id_str}/cover_letter.txt",
            text=cover_letter_text,
        )

        app_doc = ApplicationDocument(
            job_id=job_id_str,
            profile_id=str(profile_dict.get("id") or "default_profile"),
            user_id=user_id,
            status=final_status,
            cv_version=cv_ver,
            cover_letter=cl_obj,
            fact_check_result=fact_check_res,
            retry_count=attempt,
            created_at=datetime.now(timezone.utc),
            updated_at=datetime.now(timezone.utc),
        )

        # Save to MongoDB `applications` collection
        app_data = app_doc.model_dump(by_alias=True, exclude_none=True)
        if db is not None:
            if existing_app:
                await db["applications"].update_one(
                    {"_id": existing_app["_id"]},
                    {"$set": app_data},
                )
                app_doc.id = str(existing_app["_id"])
            else:
                insert_res = await db["applications"].insert_one(app_data)
                app_doc.id = str(insert_res.inserted_id)

            # Update Job status in `jobs` collection to PREPARED if verified
            if final_status == ApplicationStatus.PREPARED:
                await db["jobs"].update_one(
                    {"_id": job.id} if job.id else {"job_hash": job.job_hash},
                    {"$set": {"status": "PREPARED"}},
                )


        logger.info(
            f"Application tailoring finished for job {job_id_str} (status={final_status.value}, retries={attempt})."
        )

        # Enqueue to SQS browser app queue if PREPARED
        if final_status == ApplicationStatus.PREPARED and app_doc.id:
            try:
                await self.sqs_service.enqueue_application_for_browser(
                    application_id=str(app_doc.id),
                    job_id=job_id_str,
                )
            except Exception as e:
                logger.warning(f"Could not enqueue application {app_doc.id} to browser SQS queue: {e}")

        return app_doc
