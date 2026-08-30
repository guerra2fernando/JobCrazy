"""
CareerAgent API — Applications Routes (Phase 5)

REST endpoints for CV tailoring, fact-checking verification, application tracking,
and inspection of tailored documents.

Endpoints:
  POST /api/v1/applications/prepare         — Prepare tailored CV & cover letter for a job
  GET  /api/v1/applications                 — Paginated list of user applications
  GET  /api/v1/applications/{application_id} — Detailed application view
"""

from __future__ import annotations

import logging
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field

from apps.api.db.mongodb import get_database
from apps.api.dependencies import get_current_user
from apps.api.models.application import (
    ApplicationDocument,
    ApplicationListResponse,
    ApplicationStatus,
)
from apps.api.models.job import JobDocument
from apps.api.models.user import UserDocument
from apps.api.services.cv_service import CVService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/applications", tags=["Applications"])


class PrepareApplicationRequest(BaseModel):
    job_id: str = Field(..., description="MongoDB ObjectId string of the target job posting")


@router.post(
    "/prepare",
    response_model=ApplicationDocument,
    status_code=status.HTTP_201_CREATED,
    summary="Prepare tailored application",
    description="Generates tailored CV and cover letter, runs dual-stage fact-checker audit, and persists application.",
)
async def prepare_application(body: PrepareApplicationRequest, _cu: UserDocument = Depends(get_current_user)) -> ApplicationDocument:
    db = get_database()
    job_id = body.job_id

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

    cv_service = CVService(db=db)
    app_doc = await cv_service.generate_tailored_application(job_doc)
    return app_doc


@router.get(
    "",
    response_model=ApplicationListResponse,
    summary="List applications",
    description="Paginated list of applications in the MongoDB `applications` collection.",
)
async def list_applications(
    page: int = Query(1, ge=1),
    page_size: int = Query(20, ge=1, le=100),
    status_filter: Optional[str] = Query(None, alias="status"),
    _cu: UserDocument = Depends(get_current_user),
) -> ApplicationListResponse:
    db = get_database()

    query: dict = {}
    if status_filter:
        query["status"] = status_filter.upper()

    skip = (page - 1) * page_size
    total = await db["applications"].count_documents(query)

    cursor = (
        db["applications"].find(query)
        .sort("updated_at", -1)
        .skip(skip)
        .limit(page_size)
    )

    raw_docs = await cursor.to_list(length=page_size)
    apps = []
    for doc in raw_docs:
        doc["_id"] = str(doc["_id"])
        try:
            apps.append(ApplicationDocument.model_validate(doc))
        except Exception as e:
            logger.warning(f"Failed to parse application document {doc.get('_id')}: {e}")

    return ApplicationListResponse(
        applications=apps,
        total=total,
        page=page,
        page_size=page_size,
        has_more=(skip + len(apps)) < total,
    )


@router.get(
    "/{application_id}",
    response_model=ApplicationDocument,
    summary="Get single application detail",
    description="Fetches an application document including CV markdown, cover letter, and fact-checking audit result.",
)
async def get_application(application_id: str, _cu: UserDocument = Depends(get_current_user)) -> ApplicationDocument:
    db = get_database()

    if not ObjectId.is_valid(application_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid application_id format: {application_id!r}",
        )

    doc = await db["applications"].find_one({"_id": ObjectId(application_id)})
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Application {application_id} not found",
        )

    doc["_id"] = str(doc["_id"])
    return ApplicationDocument.model_validate(doc)
