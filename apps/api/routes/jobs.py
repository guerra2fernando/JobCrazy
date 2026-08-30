"""
CareerAgent API — Jobs Routes (Phase 3)

REST endpoints for querying, managing, and manually triggering discovery
for jobs in the MongoDB `jobs` collection.

Endpoints:
  GET  /api/v1/jobs           — Paginated list of discovered jobs
  GET  /api/v1/jobs/stats     — Aggregated job counts by status and source
  GET  /api/v1/jobs/{job_id}  — Fetch a single job document
  POST /api/v1/jobs/discover  — Manually trigger an async discovery run
"""

from __future__ import annotations

import json
import logging
from typing import List, Optional

from bson import ObjectId
from fastapi import APIRouter, BackgroundTasks, Depends, HTTPException, Query, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel

from apps.api.config import get_settings
from apps.api.db.mongodb import get_database
from apps.api.dependencies import get_current_user
from apps.api.models.job import DiscoveryResult, JobDocument, JobListResponse, JobStatus
from apps.api.models.user import UserDocument
from apps.api.services.discovery import JobDiscoveryService
from apps.api.services.discovery_runner import run_discovery
from apps.api.services.search_discovery import SearchDiscoveryService
from apps.api.services.sqs_service import get_sqs_service

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/jobs", tags=["Jobs"])


# ---------------------------------------------------------------------------
# Request / Response helpers
# ---------------------------------------------------------------------------

class DiscoverRequest(BaseModel):
    """
    Optional body for POST /api/v1/jobs/discover.

    If `configs` is omitted, falls back to DISCOVERY_CONFIGS setting.
    `sources` controls which discovery layers run:
      "boards"  — only Greenhouse/Lever/Ashby board APIs (default, backwards-compatible)
      "search"  — only search-based discovery (SerpAPI, DDG, Google CSE)
      "all"     — both layers in parallel
    """
    configs: Optional[List[dict]] = None
    dry_run: bool = False
    sources: str = "boards"
    keyword_override: Optional[str] = None
    use_serpapi: bool = True
    use_duckduckgo: bool = True
    use_google_cse: bool = False
    max_search_results: int = 50


class JobStatsResponse(BaseModel):
    total: int
    by_status: dict
    by_source: dict
    discovered_today: int


# ---------------------------------------------------------------------------
# Background task
# ---------------------------------------------------------------------------

async def _run_discovery_background(
    configs: List[dict],
    dry_run: bool,
    sources: str = "boards",
    keyword_override: Optional[str] = None,
    use_serpapi: bool = True,
    use_duckduckgo: bool = True,
    use_google_cse: bool = False,
    max_search_results: int = 50,
) -> None:
    """Thin wrapper around run_discovery for use as a FastAPI BackgroundTask."""
    try:
        await run_discovery(
            configs=configs,
            dry_run=dry_run,
            sources=sources,
            keyword_override=keyword_override,
            use_serpapi=use_serpapi,
            use_duckduckgo=use_duckduckgo,
            use_google_cse=use_google_cse,
            max_search_results=max_search_results,
        )
    except Exception as e:
        logger.error(f"Background discovery failed: {e}")


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------

@router.get(
    "",
    response_model=JobListResponse,
    summary="List discovered jobs",
    description=(
        "Returns a paginated list of jobs in the `jobs` collection. "
        "Filter by `status`, `source`, or `is_remote`. "
        "Results are sorted by `discovered_at` descending (newest first)."
    ),
)
async def list_jobs(
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    status_filter: Optional[str] = Query(None, alias="status"),
    source: Optional[str] = Query(None),
    is_remote: Optional[bool] = Query(None),
    keyword: Optional[str] = Query(None),
    _current_user: UserDocument = Depends(get_current_user),
) -> JobListResponse:
    db = get_database()

    # Build filter query
    query: dict = {}
    if status_filter:
        query["status"] = status_filter.upper()
    if source:
        query["source"] = source.lower()
    if is_remote is not None:
        query["location.is_remote"] = is_remote
    if keyword:
        query["$or"] = [
            {"title.raw": {"$regex": keyword, "$options": "i"}},
            {"company.name": {"$regex": keyword, "$options": "i"}},
        ]

    skip = (page - 1) * page_size
    total = await db.jobs.count_documents(query)

    cursor = (
        db.jobs.find(query)
        .sort("discovered_at", -1)
        .skip(skip)
        .limit(page_size)
    )

    raw_docs = await cursor.to_list(length=page_size)
    jobs = []
    for doc in raw_docs:
        doc["_id"] = str(doc["_id"])
        try:
            jobs.append(JobDocument.model_validate(doc))
        except Exception as e:
            logger.warning(f"Failed to parse job doc {doc.get('_id')}: {e}")

    return JobListResponse(
        jobs=jobs,
        total=total,
        page=page,
        page_size=page_size,
        has_more=(skip + len(jobs)) < total,
    )


@router.get(
    "/stats",
    response_model=JobStatsResponse,
    summary="Job pipeline statistics",
    description="Returns aggregated counts of jobs by status and source platform.",
)
async def get_job_stats(_current_user: UserDocument = Depends(get_current_user)) -> JobStatsResponse:
    db = get_database()

    # Total count
    total = await db.jobs.count_documents({})

    # Group by status
    status_pipeline = [
        {"$group": {"_id": "$status", "count": {"$sum": 1}}}
    ]
    by_status: dict = {}
    async for doc in db.jobs.aggregate(status_pipeline):
        by_status[doc["_id"]] = doc["count"]

    # Group by source
    source_pipeline = [
        {"$group": {"_id": "$source", "count": {"$sum": 1}}}
    ]
    by_source: dict = {}
    async for doc in db.jobs.aggregate(source_pipeline):
        by_source[doc["_id"]] = doc["count"]

    # Today's new discoveries
    from datetime import datetime, timezone
    today_start = datetime.now(timezone.utc).replace(
        hour=0, minute=0, second=0, microsecond=0
    )
    discovered_today = await db.jobs.count_documents(
        {"discovered_at": {"$gte": today_start}}
    )

    return JobStatsResponse(
        total=total,
        by_status=by_status,
        by_source=by_source,
        discovered_today=discovered_today,
    )


@router.get(
    "/{job_id}",
    response_model=JobDocument,
    summary="Get a single job",
    description="Fetch a single job document by its MongoDB ObjectId.",
)
async def get_job(job_id: str, _current_user: UserDocument = Depends(get_current_user)) -> JobDocument:
    db = get_database()

    if not ObjectId.is_valid(job_id):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid job_id format: {job_id!r}",
        )

    doc = await db.jobs.find_one({"_id": ObjectId(job_id)})
    if not doc:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Job {job_id} not found",
        )

    doc["_id"] = str(doc["_id"])
    return JobDocument.model_validate(doc)


@router.post(
    "/discover",
    response_model=dict,
    status_code=status.HTTP_202_ACCEPTED,
    summary="Trigger a discovery run",
    description=(
        "Manually trigger an async job discovery run. "
        "The run executes in the background — the response is returned immediately. "
        "Optionally pass a `configs` array to override the default discovery sources."
    ),
)
async def trigger_discovery(
    body: DiscoverRequest,
    background_tasks: BackgroundTasks,
    _current_user: UserDocument = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> dict:
    settings = get_settings()

    # Resolve configs: body > user_settings MongoDB > env var > dev fallback
    if body.configs:
        configs = body.configs
    else:
        user_settings_doc = await db.user_settings.find_one({"user_id": str(_current_user.id)})
        if user_settings_doc and user_settings_doc.get("board_configs"):
            configs = [
                {"source": bc["source"], "board_token": bc["board_token"]}
                for bc in user_settings_doc["board_configs"]
            ]
        else:
            raw = getattr(settings, "DISCOVERY_CONFIGS", "[]")
            try:
                configs = json.loads(raw)
            except Exception:
                configs = []

    if not configs:
        # Dev fallback
        configs = [
            {"source": "greenhouse", "board_token": "gitlab"},
            {"source": "greenhouse", "board_token": "hubspot"},
        ]

    valid_sources = {"boards", "search", "all"}
    sources = body.sources if body.sources in valid_sources else "boards"

    background_tasks.add_task(
        _run_discovery_background,
        configs=configs,
        dry_run=body.dry_run,
        sources=sources,
        keyword_override=body.keyword_override,
        use_serpapi=body.use_serpapi,
        use_duckduckgo=body.use_duckduckgo,
        use_google_cse=body.use_google_cse,
        max_search_results=body.max_search_results,
    )

    return {
        "status": "accepted",
        "message": "Discovery run started in background",
        "dry_run": body.dry_run,
        "sources": sources,
        "configs_count": len(configs),
    }
