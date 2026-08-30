"""
CareerAgent API — APScheduler Service (Phase 7B)

Manages per-user scheduled discovery jobs using AsyncIOScheduler.
Each user can have at most one scheduled job, keyed by user_id.
"""

from __future__ import annotations

import logging
from typing import Optional

from apscheduler.schedulers.asyncio import AsyncIOScheduler

logger = logging.getLogger(__name__)

_scheduler = AsyncIOScheduler()


def get_scheduler() -> AsyncIOScheduler:
    """Return the singleton scheduler instance."""
    return _scheduler


async def init_scheduler(db) -> None:
    """
    Start the APScheduler instance and reload all previously configured
    per-user jobs from the `user_settings` collection.

    Called once at application startup (inside the FastAPI lifespan).
    """
    _scheduler.start()

    loaded = 0
    async for doc in db.user_settings.find({"schedule_hours": {"$ne": None}}):
        user_id = doc.get("user_id")
        hours = doc.get("schedule_hours")
        if user_id and hours:
            _add_user_job(user_id, hours)
            loaded += 1

    logger.info(f"Scheduler initialized. Loaded {loaded} user schedule(s).")


async def shutdown_scheduler() -> None:
    """Gracefully stop the scheduler. Called at application shutdown."""
    if _scheduler.running:
        _scheduler.shutdown(wait=False)
    logger.info("Scheduler stopped.")


def update_user_schedule(user_id: str, schedule_hours: Optional[int]) -> None:
    """
    Add, replace, or remove a per-user discovery job.

    Called whenever the user saves their settings via PUT /api/v1/settings/discovery.
    """
    job_id = f"discovery_{user_id}"

    if schedule_hours is None:
        if _scheduler.get_job(job_id):
            _scheduler.remove_job(job_id)
            logger.info(f"Removed scheduled discovery for user {user_id}")
    else:
        _add_user_job(user_id, schedule_hours)


def _add_user_job(user_id: str, hours: int) -> None:
    """Register (or replace) an interval job for the given user."""
    from apscheduler.triggers.interval import IntervalTrigger

    job_id = f"discovery_{user_id}"
    _scheduler.add_job(
        _run_scheduled_discovery,
        trigger=IntervalTrigger(hours=hours),
        args=[user_id],
        id=job_id,
        replace_existing=True,
    )
    logger.info(f"Scheduled discovery every {hours}h for user {user_id}")


async def _run_scheduled_discovery(user_id: str) -> None:
    """
    Execute discovery for a single user using their persisted settings.

    Reads `user_settings` from MongoDB each time so that config changes
    take effect on the next scheduled run without requiring a restart.
    """
    try:
        from apps.api.db.mongodb import get_database
        from apps.api.services.discovery_runner import run_discovery

        db = get_database()
        doc = await db.user_settings.find_one({"user_id": user_id})
        if not doc:
            logger.warning(f"No settings found for scheduled user {user_id} — skipping run.")
            return

        configs = [
            {"source": bc["source"], "board_token": bc["board_token"]}
            for bc in doc.get("board_configs", [])
        ]

        sc = doc.get("search_config", {})
        sources = "all" if sc.get("enabled") else "boards"

        await run_discovery(
            configs=configs,
            dry_run=False,
            sources=sources,
            keyword_override=sc.get("keyword_override"),
            use_serpapi=sc.get("use_serpapi", True),
            use_duckduckgo=sc.get("use_duckduckgo", True),
            use_google_cse=sc.get("use_google_cse", False),
            max_search_results=sc.get("max_results", 50),
        )

    except Exception as e:
        logger.error(f"Scheduled discovery failed for user {user_id}: {e}")
