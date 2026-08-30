"""
CareerAgent API — Standalone Discovery Runner (Phase 7B)

Extracted from routes/jobs.py so it can be called both from background
HTTP tasks and from APScheduler scheduled jobs without duplicating logic.
"""

from __future__ import annotations

import logging
from typing import List, Optional

logger = logging.getLogger(__name__)


async def run_discovery(
    configs: List[dict],
    dry_run: bool,
    sources: str = "boards",
    keyword_override: Optional[str] = None,
    use_serpapi: bool = True,
    use_duckduckgo: bool = True,
    use_google_cse: bool = False,
    max_search_results: int = 50,
) -> None:
    """
    Execute a full discovery run (board discovery, search discovery, or both).

    Args:
        configs:            List of board configs, e.g. [{"source": "greenhouse", "board_token": "acme"}].
        dry_run:            If True, fetch jobs but do not write to MongoDB or enqueue SQS messages.
        sources:            "boards" | "search" | "all"
        keyword_override:   Override the auto-generated search query string.
        use_serpapi:        Enable SerpAPI as a search backend.
        use_duckduckgo:     Enable DuckDuckGo as a search backend.
        use_google_cse:     Enable Google Custom Search Engine as a search backend.
        max_search_results: Maximum number of search results to process per backend.
    """
    try:
        from apps.api.config import get_settings
        from apps.api.db.mongodb import get_database
        from apps.api.services.discovery import JobDiscoveryService
        from apps.api.services.search_discovery import SearchDiscoveryService
        from apps.api.services.sqs_service import get_sqs_service

        db = get_database()
        sqs = get_sqs_service()
        settings = get_settings()

        run_boards = sources in ("boards", "all")
        run_search = sources in ("search", "all")

        # -------------------------------------------------------------------
        # Board discovery (Greenhouse / Lever / Ashby)
        # -------------------------------------------------------------------
        if run_boards:
            board_service = JobDiscoveryService()
            board_result = await board_service.discover_and_store(
                db=db,
                configs=configs,
                sqs_service=sqs,
                dry_run=dry_run,
            )
            logger.info(
                f"Board discovery complete: new={board_result.new_jobs} "
                f"dupes={board_result.duplicates_skipped} errors={board_result.errors}"
            )

        # -------------------------------------------------------------------
        # Search-based discovery (SerpAPI / DDG / Google CSE)
        # -------------------------------------------------------------------
        if run_search:
            query = keyword_override or ""
            if not query:
                search_terms = getattr(settings, "DISCOVERY_SEARCH_TERMS", "Software Engineer")
                first_term = search_terms.split(",")[0].strip()
                locations = getattr(settings, "DISCOVERY_LOCATIONS", "Remote")
                first_loc = locations.split(",")[0].strip()
                query = f'"{first_term}" "{first_loc}"'

            search_service = SearchDiscoveryService()
            search_result = await search_service.discover_via_search(
                db=db,
                query=query,
                settings=settings,
                sqs_service=sqs,
                dry_run=dry_run,
                max_results=max_search_results,
                use_serpapi=use_serpapi,
                use_duckduckgo=use_duckduckgo,
                use_google_cse=use_google_cse,
            )
            logger.info(
                f"Search discovery complete: new={search_result.new_jobs} "
                f"dupes={search_result.duplicates_skipped} errors={search_result.errors}"
            )

    except Exception as e:
        logger.error(f"Discovery run failed: {e}")
        raise
