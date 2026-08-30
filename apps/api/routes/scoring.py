"""
CareerAgent API — Job Scoring Routes (Phase 4)

REST endpoints for AI job fit scoring against candidate profile ground-truth.

Endpoints:
  POST /api/v1/jobs/{job_id}/score   — Trigger AI scoring for a single job
  POST /api/v1/jobs/score-batch     — Trigger AI scoring batch on pending DISCOVERED jobs
  GET  /api/v1/jobs/{job_id}/score   — Retrieve existing score analysis for a job
"""

from __future__ import annotations

import logging
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from apps.api.db.mongodb import get_database
from apps.api.dependencies import get_current_user
from apps.api.models.job import JobDocument
from apps.api.models.score import JobScoreDocument, ScoreBatchResult
from apps.api.models.user import UserDocument
from apps.api.services.scoring import JobScoringService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/jobs", tags=["Scoring"])


class ScoreBatchRequest(BaseModel):
    limit: int = Field(50, ge=1, le=200, description="Maximum number of DISCOVERED jobs to score in batch")


@router.post(
    "/{job_id}/score",
    response_model=JobScoreDocument,
    summary="Score a single job posting",
    description="Evaluates candidate fit for a job posting by ID and updates job status in MongoDB.",
)
async def score_single_job(job_id: str, _cu: UserDocument = Depends(get_current_user)) -> JobScoreDocument:
    db = get_database()

    if not ObjectId.is_valid(job_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid job_id format: {job_id!r}",
        )

    raw_job = await db["jobs"].find_one({"_id": ObjectId(job_id)})
    if not raw_job:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job {job_id} not found",
        )

    raw_job["_id"] = str(raw_job["_id"])
    job_doc = JobDocument.model_validate(raw_job)

    service = JobScoringService(db=db)
    score_doc = await service.score_job(job_doc)
    return score_doc


@router.post(
    "/score-batch",
    response_model=ScoreBatchResult,
    summary="Batch score pending DISCOVERED jobs",
    description="Evaluates all pending jobs with status DISCOVERED against candidate preferences.",
)
async def score_batch_jobs(body: Optional[ScoreBatchRequest] = None, _cu: UserDocument = Depends(get_current_user)) -> ScoreBatchResult:
    db = get_database()
    limit = body.limit if body else 50

    service = JobScoringService(db=db)
    result = await service.score_pending_jobs(limit=limit)
    return result


@router.get(
    "/{job_id}/score",
    response_model=JobScoreDocument,
    summary="Get job score breakdown",
    description="Retrieves the existing AI evaluation document for a job posting.",
)
async def get_job_score(job_id: str, _cu: UserDocument = Depends(get_current_user)) -> JobScoreDocument:
    db = get_database()

    if not ObjectId.is_valid(job_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid job_id format: {job_id!r}",
        )

    score_doc = await db["job_scores"].find_one({"job_id": job_id})
    if not score_doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"No score analysis found for job {job_id}",
        )

    score_doc["_id"] = str(score_doc["_id"])
    return JobScoreDocument.model_validate(score_doc)
