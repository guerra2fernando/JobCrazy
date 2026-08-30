"""
CareerAgent API — Job Discovery Service (Phase 3)

Async connectors for Greenhouse, Lever, and Ashby public job board APIs.
Orchestrates: fetch → normalize → deduplicate → store → enqueue.

Architecture:
  JobDiscoveryService.discover_and_store(db, configs)
      └─► fetch_{greenhouse,lever,ashby}_jobs()  — async HTTP
      └─► normalizer.normalize_*()               — per-platform
      └─► _check_duplicate()                     — MongoDB find_one
      └─► db.jobs.insert_one()                   — store new jobs
      └─► SQSService.enqueue_job_for_scoring()   — optional queue push

Deduplication is enforced via the `job_hash` unique index on the
`jobs` MongoDB collection (created by `db/collections.py` at startup).
"""

from __future__ import annotations

import asyncio
import logging
from typing import Any, Dict, List, Optional

import aiohttp
from motor.motor_asyncio import AsyncIOMotorDatabase

from apps.api.models.job import DiscoveryResult, JobDocument
from apps.api.services.normalizer import (
    normalize_ashby_job,
    normalize_greenhouse_job,
    normalize_lever_job,
)

logger = logging.getLogger(__name__)

# Public Greenhouse board API — no auth required for public boards
GREENHOUSE_API_BASE = "https://boards-api.greenhouse.io/v1/boards"
# Public Lever postings API — no auth required for public postings
LEVER_API_BASE = "https://api.lever.co/v0/postings"
# Ashby public job board API
ASHBY_API_BASE = "https://api.ashbyhq.com"


# ---------------------------------------------------------------------------
# HTTP helper — shared aiohttp session per discovery run
# ---------------------------------------------------------------------------

async def _get_json(session: aiohttp.ClientSession, url: str, **kwargs) -> Any:
    """Perform a GET request and return parsed JSON. Raises on non-2xx."""
    async with session.get(url, timeout=aiohttp.ClientTimeout(total=30), **kwargs) as resp:
        resp.raise_for_status()
        return await resp.json()


async def _post_json(
    session: aiohttp.ClientSession, url: str, payload: Dict, **kwargs
) -> Any:
    """Perform a POST request with JSON body and return parsed JSON."""
    async with session.post(
        url,
        json=payload,
        timeout=aiohttp.ClientTimeout(total=30),
        **kwargs,
    ) as resp:
        resp.raise_for_status()
        return await resp.json()


# ---------------------------------------------------------------------------
# Platform fetchers
# ---------------------------------------------------------------------------

async def fetch_greenhouse_jobs(
    board_token: str,
    session: Optional[aiohttp.ClientSession] = None,
) -> List[Dict[str, Any]]:
    """
    Fetch all active job postings from a Greenhouse public job board.

    Args:
        board_token: The company's Greenhouse board slug (e.g. "stripe")
        session:     Optional shared aiohttp.ClientSession

    Returns:
        List of raw job dicts from the Greenhouse API.
    """
    url = f"{GREENHOUSE_API_BASE}/{board_token}/jobs?content=true"
    logger.info(f"Fetching Greenhouse jobs for board_token='{board_token}'")

    close_session = False
    if session is None:
        session = aiohttp.ClientSession()
        close_session = True

    try:
        data = await _get_json(session, url)
        jobs = data.get("jobs", [])
        # Inject company name from board metadata if present
        company_name = data.get("name") or board_token
        for job in jobs:
            job.setdefault("company_name", company_name)
        logger.info(f"Greenhouse [{board_token}]: fetched {len(jobs)} postings")
        return jobs
    except aiohttp.ClientResponseError as e:
        logger.error(f"Greenhouse API error [{board_token}] HTTP {e.status}: {e.message}")
        return []
    except Exception as e:
        logger.error(f"Greenhouse fetch failed [{board_token}]: {e}")
        return []
    finally:
        if close_session:
            await session.close()


async def fetch_lever_jobs(
    company_id: str,
    session: Optional[aiohttp.ClientSession] = None,
) -> List[Dict[str, Any]]:
    """
    Fetch all active job postings from a Lever public postings API.

    Args:
        company_id: The company's Lever ID slug (e.g. "stripe")
        session:    Optional shared aiohttp.ClientSession

    Returns:
        List of raw posting dicts from the Lever API.
    """
    url = f"{LEVER_API_BASE}/{company_id}"
    logger.info(f"Fetching Lever jobs for company_id='{company_id}'")

    close_session = False
    if session is None:
        session = aiohttp.ClientSession()
        close_session = True

    try:
        jobs = await _get_json(session, url)
        if not isinstance(jobs, list):
            # Some Lever responses wrap in a data key
            jobs = jobs.get("data", []) if isinstance(jobs, dict) else []
        logger.info(f"Lever [{company_id}]: fetched {len(jobs)} postings")
        return jobs
    except aiohttp.ClientResponseError as e:
        logger.error(f"Lever API error [{company_id}] HTTP {e.status}: {e.message}")
        return []
    except Exception as e:
        logger.error(f"Lever fetch failed [{company_id}]: {e}")
        return []
    finally:
        if close_session:
            await session.close()


async def fetch_ashby_jobs(
    company_id: str,
    session: Optional[aiohttp.ClientSession] = None,
) -> List[Dict[str, Any]]:
    """
    Fetch all active job postings from the Ashby public Job Board API.

    Args:
        company_id: The company's Ashby board slug (e.g. "notion")
        session:    Optional shared aiohttp.ClientSession

    Returns:
        List of raw job posting dicts from the Ashby API.
    """
    url = f"{ASHBY_API_BASE}/jobPosting.list"
    payload = {"organizationHostedJobsPageName": company_id}
    logger.info(f"Fetching Ashby jobs for company_id='{company_id}'")

    close_session = False
    if session is None:
        session = aiohttp.ClientSession()
        close_session = True

    try:
        data = await _post_json(session, url, payload)
        jobs = data.get("results", [])
        logger.info(f"Ashby [{company_id}]: fetched {len(jobs)} postings")
        return jobs
    except aiohttp.ClientResponseError as e:
        logger.error(f"Ashby API error [{company_id}] HTTP {e.status}: {e.message}")
        return []
    except Exception as e:
        logger.error(f"Ashby fetch failed [{company_id}]: {e}")
        return []
    finally:
        if close_session:
            await session.close()


# ---------------------------------------------------------------------------
# Discovery Service
# ---------------------------------------------------------------------------

class JobDiscoveryService:
    """
    Orchestrates job discovery across multiple platforms.

    Usage:
        service = JobDiscoveryService()
        result = await service.discover_and_store(db, configs)

    Config schema (list of dicts):
        [
            {"source": "greenhouse", "board_token": "stripe"},
            {"source": "lever",      "company_id":  "notion"},
            {"source": "ashby",      "company_id":  "linear"},
        ]
    """

    async def discover_and_store(
        self,
        db: AsyncIOMotorDatabase,
        configs: List[Dict[str, Any]],
        sqs_service: Optional[Any] = None,
        dry_run: bool = False,
    ) -> DiscoveryResult:
        """
        Fetch, normalize, deduplicate, and store jobs from all configured sources.

        Args:
            db:          AsyncIOMotorDatabase instance
            configs:     List of discovery configs (source + board/company ID)
            sqs_service: Optional SQSService — if provided, enqueues new jobs
            dry_run:     If True, skips MongoDB writes and SQS enqueuing

        Returns:
            DiscoveryResult with counts and new job IDs
        """
        result = DiscoveryResult()

        async with aiohttp.ClientSession() as session:
            tasks = []
            for config in configs:
                source = config.get("source", "").lower()
                if source == "greenhouse":
                    tasks.append(
                        self._fetch_and_normalize_greenhouse(config, session)
                    )
                elif source == "lever":
                    tasks.append(self._fetch_and_normalize_lever(config, session))
                elif source == "ashby":
                    tasks.append(self._fetch_and_normalize_ashby(config, session))
                else:
                    logger.warning(f"Unknown source '{source}' in config — skipping")

            # Run all platform fetches concurrently
            platform_results = await asyncio.gather(*tasks, return_exceptions=True)

        normalized_jobs: List[JobDocument] = []
        for pr in platform_results:
            if isinstance(pr, Exception):
                logger.error(f"Discovery task failed: {pr}")
                result.errors += 1
                result.error_details.append(str(pr))
            elif isinstance(pr, list):
                normalized_jobs.extend(pr)

        result.total_fetched = len(normalized_jobs)

        # Deduplicate + store
        for job in normalized_jobs:
            try:
                is_dup = await self._check_duplicate(db, job.job_hash, dry_run)
                if is_dup:
                    result.duplicates_skipped += 1
                    continue

                if not dry_run:
                    # Insert into MongoDB
                    doc = job.model_dump(by_alias=True, exclude={"id"})
                    insert_result = await db.jobs.insert_one(doc)
                    job_id = str(insert_result.inserted_id)
                    result.new_job_ids.append(job_id)

                    # Enqueue for AI scoring
                    if sqs_service:
                        try:
                            await sqs_service.enqueue_job_for_scoring(job_id)
                        except Exception as sqs_err:
                            logger.warning(f"SQS enqueue failed for job {job_id}: {sqs_err}")
                else:
                    # Dry-run: simulate insert
                    logger.info(
                        f"[DRY RUN] Would insert job: {job.title.raw} @ {job.company.name}"
                    )
                    result.new_job_ids.append("dry-run-id")

                result.new_jobs += 1

            except Exception as e:
                logger.error(
                    f"Failed to store job hash={job.job_hash[:8]}…: {e}"
                )
                result.errors += 1
                result.error_details.append(str(e))

        logger.info(
            f"Discovery complete: fetched={result.total_fetched} "
            f"new={result.new_jobs} dupes={result.duplicates_skipped} "
            f"errors={result.errors}"
        )
        return result

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    async def _check_duplicate(
        self, db: AsyncIOMotorDatabase, job_hash: str, dry_run: bool = False
    ) -> bool:
        """
        Check if a job with this hash already exists in MongoDB.

        Rule 4 Safeguard: Any duplicate hash means the job is silently skipped.
        """
        if dry_run:
            return False
        existing = await db.jobs.find_one({"job_hash": job_hash}, {"_id": 1})
        return existing is not None

    async def _fetch_and_normalize_greenhouse(
        self, config: Dict[str, Any], session: aiohttp.ClientSession
    ) -> List[JobDocument]:
        board_token = config.get("board_token", "")
        if not board_token:
            logger.warning("Greenhouse config missing 'board_token' — skipping")
            return []
        raw_jobs = await fetch_greenhouse_jobs(board_token, session=session)
        normalized = []
        for raw in raw_jobs:
            try:
                normalized.append(normalize_greenhouse_job(raw, board_token=board_token))
            except Exception as e:
                logger.warning(f"Greenhouse normalization failed for job id={raw.get('id')}: {e}")
        return normalized

    async def _fetch_and_normalize_lever(
        self, config: Dict[str, Any], session: aiohttp.ClientSession
    ) -> List[JobDocument]:
        company_id = config.get("company_id", "")
        if not company_id:
            logger.warning("Lever config missing 'company_id' — skipping")
            return []
        raw_jobs = await fetch_lever_jobs(company_id, session=session)
        normalized = []
        for raw in raw_jobs:
            try:
                normalized.append(normalize_lever_job(raw, company_id=company_id))
            except Exception as e:
                logger.warning(f"Lever normalization failed for job id={raw.get('id')}: {e}")
        return normalized

    async def _fetch_and_normalize_ashby(
        self, config: Dict[str, Any], session: aiohttp.ClientSession
    ) -> List[JobDocument]:
        company_id = config.get("company_id", "")
        if not company_id:
            logger.warning("Ashby config missing 'company_id' — skipping")
            return []
        raw_jobs = await fetch_ashby_jobs(company_id, session=session)
        normalized = []
        for raw in raw_jobs:
            try:
                normalized.append(normalize_ashby_job(raw, company_id=company_id))
            except Exception as e:
                logger.warning(f"Ashby normalization failed for job id={raw.get('id')}: {e}")
        return normalized
