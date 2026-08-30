"""
CareerAgent API — AI Job Scoring Service (Phase 4)

Evaluates job postings against user candidate profiles using Amazon Bedrock
(Claude 3.5 Sonnet / Claude 3 Haiku) or local heuristic fallback for dev/testing.

Handles:
  - Bedrock LLM scoring invocation with strict JSON output parsing
  - Local heuristic scoring fallback for offline / credential-less environments
  - MongoDB `job_scores` persistence and `jobs` status updates (SCORED vs SKIPPED)
  - Downstream SQS queuing for AUTO_APPLY candidates (overall_score >= 85)
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import datetime, timezone
from functools import partial
from typing import Any, Dict, List, Optional, Tuple

import boto3
from botocore.exceptions import ClientError
from motor.motor_asyncio import AsyncIOMotorDatabase

from apps.api.config import get_settings
from apps.api.db.mongodb import get_database
from apps.api.models.job import JobDocument, JobStatus
from apps.api.models.profile import UserProfileDocument
from apps.api.models.score import (
    JobScoreDocument,
    ScoreBatchResult,
    ScoreBreakdown,
    ScoringRecommendation,
)
from apps.api.services.sqs_service import SQSService, get_sqs_service
from packages.prompts.scoring_prompt import (
    JOB_SCORING_SYSTEM_PROMPT,
    build_scoring_user_prompt,
)

logger = logging.getLogger(__name__)


class JobScoringService:
    """
    AI Job Scoring Engine powered by Amazon Bedrock with heuristic fallback.
    """

    def __init__(
        self,
        db: Optional[AsyncIOMotorDatabase] = None,
        sqs_service: Optional[SQSService] = None,
    ) -> None:
        self.settings = get_settings()
        self.db = db
        self.sqs_service = sqs_service or get_sqs_service()
        self._bedrock_client = None

    def _get_db() -> AsyncIOMotorDatabase:
        if self.db is not None:
            return self.db
        return get_database()

    def _get_bedrock_client(self):
        """Lazy initialization of boto3 bedrock-runtime client."""
        if self._bedrock_client is None:
            self._bedrock_client = boto3.client(
                "bedrock-runtime",
                region_name=self.settings.AWS_REGION,
            )
        return self._bedrock_client

    # ---------------------------------------------------------------------------
    # Bedrock Execution Helpers
    # ---------------------------------------------------------------------------

    def _invoke_bedrock_sync(self, prompt: str) -> str:
        """Synchronous Amazon Bedrock invoke_model call."""
        client = self._get_bedrock_client()
        model_id = self.settings.BEDROCK_HAIKU_MODEL_ID or self.settings.BEDROCK_MODEL_ID

        payload = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 1024,
            "system": JOB_SCORING_SYSTEM_PROMPT,
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.2,
        }

        response = client.invoke_model(
            modelId=model_id,
            contentType="application/json",
            accept="application/json",
            body=json.dumps(payload),
        )
        response_body = json.loads(response.get("body").read().decode("utf-8"))
        
        # Extract text content from Anthropic response structure
        content = response_body.get("content", [])
        if content and isinstance(content, list):
            return content[0].get("text", "")
        return ""

    async def _invoke_bedrock(self, prompt: str) -> Optional[Dict[str, Any]]:
        """Async wrapper for Bedrock LLM invocation."""
        try:
            loop = asyncio.get_event_loop()
            fn = partial(self._invoke_bedrock_sync, prompt)
            raw_response = await loop.run_in_executor(None, fn)
            
            # Extract JSON substring if wrapped in markdown code blocks
            clean_json = raw_response.strip()
            if "```json" in clean_json:
                clean_json = clean_json.split("```json")[1].split("```")[0].strip()
            elif "```" in clean_json:
                clean_json = clean_json.split("```")[1].split("```")[0].strip()

            return json.loads(clean_json)
        except (ClientError, Exception) as e:
            logger.warning(f"Bedrock scoring invocation failed or credentials unconfigured ({e}). Falling back to heuristic scorer.")
            return None

    # ---------------------------------------------------------------------------
    # Heuristic Fallback Scorer (Offline / Dev / Test Mode)
    # ---------------------------------------------------------------------------

    def _evaluate_heuristic(
        self,
        job: JobDocument,
        profile: Dict[str, Any],
    ) -> Dict[str, Any]:
        """
        Calculates realistic match scores using deterministic heuristics when LLM is unavailable.
        """
        title_lower = (job.title.raw or "").lower()
        desc_lower = (job.description or "").lower()
        reqs_lower = " ".join([r.lower() for r in (job.requirements or [])])
        combined_text = f"{title_lower} {desc_lower} {reqs_lower}"

        # 1. Skill Match
        candidate_skills = profile.get("skills", [])
        matched_skills = []
        missing_skills = []
        
        for skill_item in candidate_skills:
            skill_name = skill_item.get("name", "").lower() if isinstance(skill_item, dict) else str(skill_item).lower()
            if skill_name and skill_name in combined_text:
                matched_skills.append(skill_name)
            elif skill_name:
                missing_skills.append(skill_name)

        if candidate_skills:
            skill_match = min(1.0, max(0.4, len(matched_skills) / max(1, len(candidate_skills))))
        else:
            skill_match = 0.75

        # 2. Seniority & Title Match
        target_roles = profile.get("preferences", {}).get("target_roles", [])
        title_matched = False
        if target_roles:
            for tr in target_roles:
                if tr.lower() in title_lower or title_lower in tr.lower():
                    title_matched = True
                    break
            seniority_match = 0.95 if title_matched else 0.70
        else:
            seniority_match = 0.85

        # 3. Location & Remote Match
        pref_remote = profile.get("preferences", {}).get("remote_preference", "any").lower()
        job_is_remote = job.location.is_remote
        
        if pref_remote in ["remote_only", "remote"] and job_is_remote:
            location_match = 1.0
        elif pref_remote in ["remote_only", "remote"] and not job_is_remote:
            location_match = 0.5
        else:
            location_match = 0.9

        # 4. Experience & Industry Match
        experience_match = 0.85
        industry_match = 0.80
        salary_match = 0.85

        # Red flags check
        red_flags = []
        if pref_remote in ["remote_only", "remote"] and not job_is_remote:
            red_flags.append("Role is onsite/hybrid but candidate prefers remote-only.")

        # Compute overall score (0-100)
        weighted_score = (
            skill_match * 0.35 +
            experience_match * 0.25 +
            seniority_match * 0.15 +
            location_match * 0.15 +
            salary_match * 0.10
        )
        overall_score = int(round(weighted_score * 100))
        
        # Recommendation logic
        if overall_score >= 85 and not red_flags:
            recommendation = "AUTO_APPLY"
        elif overall_score >= 70:
            recommendation = "REVIEW"
        else:
            recommendation = "SKIP"

        interview_prob = round(weighted_score * 0.8, 2)

        reasons = [
            f"Skill alignment on key technical stack ({len(matched_skills)} matched).",
            f"Location & work mode compatibility ({'Remote' if job_is_remote else job.location.raw}).",
        ]
        if title_matched:
            reasons.append(f"Job title '{job.title.raw}' aligns with candidate target roles.")

        return {
            "overall_score": overall_score,
            "interview_probability": interview_prob,
            "breakdown": {
                "skill_match": round(skill_match, 2),
                "experience_match": round(experience_match, 2),
                "seniority_match": round(seniority_match, 2),
                "industry_match": round(industry_match, 2),
                "location_match": round(location_match, 2),
                "salary_match": round(salary_match, 2),
            },
            "reasons": reasons,
            "missing_requirements": missing_skills[:5],
            "red_flags": red_flags,
            "recommendation": recommendation,
        }

    # ---------------------------------------------------------------------------
    # Public Scoring Methods
    # ---------------------------------------------------------------------------

    async def get_candidate_profile(self) -> Dict[str, Any]:
        """Fetch primary user profile from MongoDB or supply robust default for scoring."""
        db = self._get_db()
        doc = await db["profiles"].find_one()
        if doc:
            return doc
        
        # Default candidate profile context when db profiles is unseeded
        return {
            "id": "default_user",
            "full_name": "Candidate",
            "preferences": {
                "target_roles": ["Software Engineer", "Backend Engineer", "Senior Engineer", "Full Stack Engineer"],
                "remote_preference": "remote_only",
                "salary_min": 120000,
            },
            "skills": [
                {"name": "Python", "category": "Backend"},
                {"name": "FastAPI", "category": "Backend"},
                {"name": "TypeScript", "category": "Frontend"},
                {"name": "React", "category": "Frontend"},
                {"name": "MongoDB", "category": "Database"},
                {"name": "AWS", "category": "Cloud"},
                {"name": "Docker", "category": "DevOps"},
            ],
            "work_experiences": [
                {"company": "Tech Corp", "title": "Senior Software Engineer", "verified": True}
            ],
        }

    async def score_job(
        self,
        job: JobDocument,
        profile_dict: Optional[Dict[str, Any]] = None,
    ) -> JobScoreDocument:
        """
        Evaluate candidate fit for a job document, save score to MongoDB,
        update job status, and enqueue to SQS if AUTO_APPLY.
        """
        db = self._get_db()
        if profile_dict is None:
            profile_dict = await self.get_candidate_profile()

        # Step 1: Prompt preparation & LLM call (or heuristic fallback)
        prompt = build_scoring_user_prompt(profile_dict, job.model_dump())
        eval_result = await self._invoke_bedrock(prompt)
        model_used = self.settings.BEDROCK_HAIKU_MODEL_ID or self.settings.BEDROCK_MODEL_ID

        if eval_result is None or "overall_score" not in eval_result:
            eval_result = self._evaluate_heuristic(job, profile_dict)
            model_used = "heuristic_fallback"

        # Step 2: Validate breakdown and recommendation
        breakdown_dict = eval_result.get("breakdown", {})
        breakdown = ScoreBreakdown(
            skill_match=float(breakdown_dict.get("skill_match", 0.8)),
            experience_match=float(breakdown_dict.get("experience_match", 0.8)),
            seniority_match=float(breakdown_dict.get("seniority_match", 0.8)),
            industry_match=float(breakdown_dict.get("industry_match", 0.8)),
            location_match=float(breakdown_dict.get("location_match", 0.8)),
            salary_match=float(breakdown_dict.get("salary_match", 0.8)),
        )

        rec_str = str(eval_result.get("recommendation", "REVIEW")).upper()
        if rec_str not in [r.value for r in ScoringRecommendation]:
            rec_str = "REVIEW"
        recommendation = ScoringRecommendation(rec_str)

        overall_score = int(eval_result.get("overall_score", 75))
        interview_prob = float(eval_result.get("interview_probability", 0.6))

        # Step 3: Construct JobScoreDocument
        score_doc = JobScoreDocument(
            job_id=str(job.id or ""),
            profile_id=str(profile_dict.get("id") or profile_dict.get("_id") or "default_user"),
            overall_score=overall_score,
            interview_probability=interview_prob,
            breakdown=breakdown,
            reasons=eval_result.get("reasons", []),
            missing_requirements=eval_result.get("missing_requirements", []),
            red_flags=eval_result.get("red_flags", []),
            recommendation=recommendation,
            model_used=model_used,
            scored_at=datetime.now(timezone.utc),
        )

        # Step 4: Upsert into MongoDB `job_scores` collection
        score_data = score_doc.model_dump(by_alias=True, exclude_none=True)
        upsert_res = await db["job_scores"].update_one(
            {"job_id": str(job.id or "")},
            {"$set": score_data},
            upsert=True,
        )
        if upsert_res.upserted_id:
            score_doc.id = str(upsert_res.upserted_id)

        # Step 5: Update job document status in MongoDB `jobs` collection
        new_job_status = (
            JobStatus.SCORED
            if overall_score >= 70
            else JobStatus.SKIPPED
        )
        await db["jobs"].update_one(
            {"_id": job.id} if job.id else {"job_hash": job.job_hash},
            {"$set": {"status": new_job_status.value}},
        )
        logger.info(f"Scored job {job.id} (score={overall_score}, rec={recommendation.value}). Job status set to {new_job_status.value}.")

        # Step 6: Enqueue to CV generation queue if recommendation is AUTO_APPLY
        if recommendation == ScoringRecommendation.AUTO_APPLY:
            try:
                await self.sqs_service.enqueue_job_for_cv_generation(
                    job_id=str(job.id or ""),
                    score_id=str(score_doc.id or ""),
                )
            except Exception as e:
                logger.warning(f"Could not enqueue job {job.id} to CV generation SQS queue: {e}")

        return score_doc

    async def score_pending_jobs(self, limit: int = 50) -> ScoreBatchResult:
        """
        Fetch all DISCOVERED jobs from MongoDB and evaluate candidate fit.
        """
        db = self._get_db()
        profile = await self.get_candidate_profile()

        cursor = db["jobs"].find({"status": JobStatus.DISCOVERED.value}).limit(limit)
        raw_docs = await cursor.to_list(length=limit)

        result = ScoreBatchResult(total_jobs=len(raw_docs))
        if not raw_docs:
            logger.info("No pending DISCOVERED jobs found to score.")
            return result

        for raw_job in raw_docs:
            try:
                job_doc = JobDocument.model_validate(raw_job)
                score_doc = await self.score_job(job_doc, profile)
                
                result.scored_count += 1
                result.scored_job_ids.append(str(job_doc.id or ""))

                if score_doc.recommendation == ScoringRecommendation.AUTO_APPLY:
                    result.auto_apply_count += 1
                elif score_doc.recommendation == ScoringRecommendation.REVIEW:
                    result.review_count += 1
                else:
                    result.skipped_count += 1

            except Exception as e:
                logger.error(f"Error scoring job {raw_job.get('_id')}: {e}")
                result.errors_count += 1
                result.error_details.append(f"Job {raw_job.get('_id')}: {str(e)}")

        logger.info(f"Completed batch scoring. Total={result.total_jobs}, Scored={result.scored_count}, AutoApply={result.auto_apply_count}, Review={result.review_count}, Skipped={result.skipped_count}")
        return result
