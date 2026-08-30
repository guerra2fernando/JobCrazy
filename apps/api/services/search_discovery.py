"""
CareerAgent API — Search-Based Job Discovery Service (Phase 6)

Three-layer search strategy:
  Layer 1 — SerpAPI Google Jobs engine (structured JSON, no scraping)
  Layer 2 — DuckDuckGo HTML scrape → LinkedIn public job pages via Playwright
  Layer 3 — Google Custom Search JSON API (free: 100 req/day)

All three layers deduplicate against the jobs collection via job_hash.
Claude Haiku extracts structured job data from raw HTML (Layer 2).
"""

from __future__ import annotations

import asyncio
import logging
import re
import random
from typing import Any, Dict, List, Optional, Tuple  # noqa: F401
from urllib.parse import urlparse

import aiohttp
from motor.motor_asyncio import AsyncIOMotorDatabase

from apps.api.config import get_settings
from apps.api.models.job import DiscoveryResult, JobDocument
from apps.api.models.profile import UserProfileDocument
from apps.api.services.bedrock_client import get_bedrock_client
from apps.api.services.normalizer import normalize_generic_job

logger = logging.getLogger(__name__)

# ---------------------------------------------------------------------------
# User-Agent rotation pool (Layer 2 rate evasion)
# ---------------------------------------------------------------------------

_USER_AGENTS = [
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/123.0.0.0 Safari/537.36",
    "Mozilla/5.0 (X11; Linux x86_64; rv:124.0) Gecko/20100101 Firefox/124.0",
    "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/605.1.15 (KHTML, like Gecko) Version/17.4 Safari/605.1.15",
]

_EXTRACTION_SYSTEM = (
    "You are a job posting data extractor. Extract ONLY what is explicitly stated. "
    "Return JSON only. Null for any missing field. Never invent or infer facts."
)

_EXTRACTION_PROMPT = """Extract job posting data from the HTML below. Return JSON only:
{{
  "title": "string or null",
  "company": "string or null",
  "location": "string or null",
  "is_remote": true or false,
  "salary_min": number or null,
  "salary_max": number or null,
  "description": "plain text description, max 2000 chars",
  "apply_url": "string or null",
  "requirements": ["up to 10 requirement strings"]
}}

HTML (truncated to 8000 chars):
{html}
"""


# ---------------------------------------------------------------------------
# Query builder
# ---------------------------------------------------------------------------

def build_search_query(
    profile: UserProfileDocument,
    keyword_override: Optional[str] = None,
) -> str:
    """
    Build a search query from a candidate profile.
    Format: ("{title1}" OR "{title2}") ("{loc1}" OR "remote") (skill1 OR skill2 OR skill3)
    """
    if keyword_override and keyword_override.strip():
        return keyword_override.strip()

    prefs = profile.preferences
    titles = prefs.target_titles[:3]
    locations = prefs.desired_locations[:2]
    skills = profile.skills[:3]

    title_part = " OR ".join(f'"{t}"' for t in titles) if titles else '"Software Engineer"'
    if len(titles) > 1:
        title_part = f"({title_part})"

    loc_parts = list(locations)
    if prefs.remote_preference in ("remote_only", "hybrid"):
        if "remote" not in [loc.lower() for loc in loc_parts]:
            loc_parts.append("remote")
    if loc_parts:
        loc_part = " OR ".join(f'"{loc}"' for loc in loc_parts[:3])
        loc_part = f"({loc_part})"
    else:
        loc_part = '"remote"'

    skill_part = ""
    if skills:
        skill_part = " " + " OR ".join(skills[:3])

    return f"{title_part} {loc_part}{skill_part} -internship -junior"


# ---------------------------------------------------------------------------
# Layer 1 — SerpAPI Google Jobs
# ---------------------------------------------------------------------------

async def search_google_jobs(
    query: str,
    api_key: str,
    page: int = 0,
    session: Optional[aiohttp.ClientSession] = None,
) -> List[Dict[str, Any]]:
    """Call SerpAPI google_jobs engine. Returns list of raw job result dicts."""
    if not api_key:
        logger.debug("SERPAPI_KEY not configured — skipping SerpAPI layer")
        return []

    params = {
        "engine": "google_jobs",
        "q": query,
        "start": page * 10,
        "api_key": api_key,
        "num": "10",
    }

    close_session = session is None
    if close_session:
        session = aiohttp.ClientSession()

    try:
        async with session.get(
            "https://serpapi.com/search",
            params=params,
            timeout=aiohttp.ClientTimeout(total=20),
        ) as resp:
            resp.raise_for_status()
            data = await resp.json()
            results = data.get("jobs_results", [])
            logger.info(f"SerpAPI Google Jobs: {len(results)} results for query={query!r:.60}")
            return results
    except aiohttp.ClientResponseError as e:
        logger.warning(f"SerpAPI HTTP {e.status}: {e.message}")
        return []
    except Exception as e:
        logger.warning(f"SerpAPI failed: {e}")
        return []
    finally:
        if close_session and session:
            await session.close()


def _normalize_serpapi_job(raw: Dict[str, Any]) -> Optional[JobDocument]:
    """Convert a SerpAPI jobs_results item into a JobDocument."""
    try:
        title = raw.get("title", "")
        company = raw.get("company_name", "")
        location = raw.get("location", "Remote")
        description = raw.get("description", "")
        apply_link = ""
        apply_options = raw.get("apply_options", [])
        if apply_options:
            apply_link = apply_options[0].get("link", "")

        # Salary extraction from detected_extensions
        detected = raw.get("detected_extensions", {}) or {}
        salary_min = salary_max = None
        salary_str = detected.get("salary", "")
        if salary_str:
            nums = re.findall(r"\d+", salary_str.replace(",", ""))
            int_nums = [int(n) for n in nums if n.isdigit() and int(n) > 1000]
            if len(int_nums) >= 2:
                salary_min, salary_max = int_nums[0], int_nums[1]
            elif len(int_nums) == 1:
                salary_min = int_nums[0]

        return normalize_generic_job(
            {
                "title": title,
                "company": company,
                "location": location,
                "description": description,
                "url": apply_link,
                "salary_min": salary_min,
                "salary_max": salary_max,
                "source_job_id": raw.get("job_id", ""),
            },
            source="serpapi",
        )
    except Exception as e:
        logger.warning(f"SerpAPI job normalization failed: {e}")
        return None


# ---------------------------------------------------------------------------
# Layer 2 — DuckDuckGo HTML scrape → LinkedIn public pages via Playwright
# ---------------------------------------------------------------------------

async def search_duckduckgo_linkedin_urls(
    query: str,
    session: aiohttp.ClientSession,
    max_results: int = 10,
) -> List[str]:
    """
    Search DuckDuckGo HTML endpoint for LinkedIn job URLs.
    Returns list of linkedin.com/jobs/view URLs (deduplicated).
    """
    headers = {
        "User-Agent": random.choice(_USER_AGENTS),
        "Accept-Language": "en-US,en;q=0.9",
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }
    ddg_query = f"site:linkedin.com/jobs/view {query}"

    try:
        async with session.post(
            "https://html.duckduckgo.com/html/",
            data={"q": ddg_query, "b": ""},
            headers=headers,
            timeout=aiohttp.ClientTimeout(total=15),
        ) as resp:
            if resp.status != 200:
                logger.warning(f"DuckDuckGo returned HTTP {resp.status}")
                return []
            html = await resp.text()
    except Exception as e:
        logger.warning(f"DuckDuckGo request failed: {e}")
        return []

    linkedin_urls = re.findall(
        r'href="(https://(?:www\.)?linkedin\.com/jobs/view/[^"&]+)"',
        html,
    )

    seen: set = set()
    unique: List[str] = []
    for u in linkedin_urls:
        clean = u.split("?")[0]
        if clean not in seen:
            seen.add(clean)
            unique.append(clean)
        if len(unique) >= max_results:
            break

    logger.info(f"DuckDuckGo: found {len(unique)} LinkedIn job URLs")
    return unique


async def fetch_and_extract_job(
    url: str,
    bedrock_client: Any,
) -> Optional[JobDocument]:
    """
    Fetch a public job page with Playwright and extract structured data via Claude Haiku.
    Playwright is imported lazily — gracefully skipped if not installed.
    """
    try:
        from playwright.async_api import async_playwright
    except ImportError:
        logger.warning("Playwright not installed — skipping DDG/LinkedIn layer. Run: playwright install chromium")
        return None

    html_content = ""
    try:
        async with async_playwright() as pw:
            browser = await pw.chromium.launch(headless=True)
            context = await browser.new_context(
                user_agent=random.choice(_USER_AGENTS),
                locale="en-US",
            )
            page = await context.new_page()
            await page.goto(url, wait_until="domcontentloaded", timeout=20000)
            await page.wait_for_timeout(2000)
            html_content = await page.content()
            await browser.close()
    except Exception as e:
        logger.warning(f"Playwright fetch failed for {url}: {e}")
        return None

    if not html_content:
        return None

    # Strip script/style, collapse whitespace, truncate to 8000 chars
    cleaned = re.sub(r"<(script|style)[^>]*>.*?</\1>", " ", html_content, flags=re.DOTALL | re.IGNORECASE)
    cleaned = re.sub(r"<[^>]+>", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip()[:8000]

    try:
        extracted = await bedrock_client.invoke_claude_haiku_json(
            prompt=_EXTRACTION_PROMPT.format(html=cleaned),
            system_prompt=_EXTRACTION_SYSTEM,
            max_tokens=1024,
            temperature=0.0,
        )
    except Exception as e:
        logger.warning(f"Haiku extraction failed for {url}: {e}")
        return None

    if not extracted.get("title") or not extracted.get("company"):
        logger.debug(f"Haiku returned no title/company for {url} — skipping")
        return None

    try:
        location = extracted.get("location") or ("Remote" if extracted.get("is_remote") else "Unknown")
        return normalize_generic_job(
            {
                "title": extracted.get("title", ""),
                "company": extracted.get("company", ""),
                "location": location,
                "description": extracted.get("description", ""),
                "url": extracted.get("apply_url") or url,
                "salary_min": extracted.get("salary_min"),
                "salary_max": extracted.get("salary_max"),
            },
            source="linkedin",
        )
    except Exception as e:
        logger.warning(f"Normalization failed for {url}: {e}")
        return None


# ---------------------------------------------------------------------------
# Layer 3 — Google Custom Search JSON API
# ---------------------------------------------------------------------------

async def search_google_cse(
    query: str,
    cse_key: str,
    cse_id: str,
    session: aiohttp.ClientSession,
    max_results: int = 10,
) -> List[Tuple[str, str]]:
    """
    Search Google Custom Search JSON API for board URLs.
    Returns list of (url, snippet) tuples.
    """
    if not cse_key or not cse_id:
        logger.debug("GOOGLE_CSE_KEY / GOOGLE_CSE_ID not configured — skipping CSE layer")
        return []

    board_query = f"site:greenhouse.io OR site:lever.co OR site:ashbyhq.com {query}"

    try:
        async with session.get(
            "https://www.googleapis.com/customsearch/v1",
            params={
                "key": cse_key,
                "cx": cse_id,
                "q": board_query,
                "num": min(max_results, 10),
            },
            timeout=aiohttp.ClientTimeout(total=15),
        ) as resp:
            if resp.status == 429:
                logger.warning("Google CSE quota exceeded (100 req/day)")
                return []
            resp.raise_for_status()
            data = await resp.json()
    except aiohttp.ClientResponseError as e:
        logger.warning(f"Google CSE HTTP {e.status}: {e.message}")
        return []
    except Exception as e:
        logger.warning(f"Google CSE failed: {e}")
        return []

    items = data.get("items", [])
    results = [(item.get("link", ""), item.get("snippet", "")) for item in items if item.get("link")]
    logger.info(f"Google CSE: {len(results)} board URLs found")
    return results


def _detect_board_from_url(url: str) -> Optional[Dict[str, str]]:
    """
    Detect board type and company ID from a job board URL.
    Returns a discovery config dict or None if unrecognized.
    """
    parsed = urlparse(url)
    host = parsed.netloc.lower()
    path = parsed.path
    query_str = parsed.query

    # Greenhouse
    gh_path = re.search(r"/boards?/([a-z0-9_-]+)", path, re.IGNORECASE)
    gh_query = re.search(r"for=([a-z0-9_-]+)", query_str, re.IGNORECASE)
    if "greenhouse.io" in host and (gh_path or gh_query):
        token = gh_path.group(1) if gh_path else (gh_query.group(1) if gh_query else "")
        if token:
            return {"source": "greenhouse", "board_token": token}

    # Lever
    lever_match = re.search(r"/postings?/([a-z0-9_-]+)", path, re.IGNORECASE)
    if "lever.co" in host and lever_match:
        return {"source": "lever", "company_id": lever_match.group(1)}

    # Ashby
    ashby_match = re.search(r"^/([a-z0-9_-]+)/?$", path, re.IGNORECASE)
    if "ashbyhq.com" in host and ashby_match:
        company = ashby_match.group(1)
        if company not in ("", "jobs", "careers", "apply"):
            return {"source": "ashby", "company_id": company}

    return None


# ---------------------------------------------------------------------------
# SearchDiscoveryService
# ---------------------------------------------------------------------------

class SearchDiscoveryService:
    """
    Orchestrates search-based job discovery across SerpAPI, DuckDuckGo/LinkedIn,
    and Google CSE. Deduplicates against MongoDB jobs collection via job_hash.
    """

    async def discover_via_search(
        self,
        db: AsyncIOMotorDatabase,
        query: str,
        settings: Any = None,
        sqs_service: Optional[Any] = None,
        dry_run: bool = False,
        max_results: int = 50,
        use_serpapi: bool = True,
        use_duckduckgo: bool = True,
        use_google_cse: bool = False,
    ) -> DiscoveryResult:
        """
        Run all configured search layers and store new jobs.

        Args:
            db:             AsyncIOMotorDatabase
            query:          Search query string
            settings:       App settings (loaded if None)
            sqs_service:    Optional SQS service for enqueuing new jobs for scoring
            dry_run:        Skip writes if True
            max_results:    Total results cap across all layers
            use_serpapi:    Enable Layer 1 (SerpAPI)
            use_duckduckgo: Enable Layer 2 (DDG + LinkedIn + Playwright)
            use_google_cse: Enable Layer 3 (Google CSE → board detection)
        """
        if settings is None:
            settings = get_settings()

        result = DiscoveryResult()
        all_jobs: List[JobDocument] = []

        async with aiohttp.ClientSession() as session:
            # Layer 1 — SerpAPI
            if use_serpapi:
                serpapi_raw = await search_google_jobs(
                    query=query,
                    api_key=getattr(settings, "SERPAPI_KEY", ""),
                    page=0,
                    session=session,
                )
                for raw in serpapi_raw:
                    job = _normalize_serpapi_job(raw)
                    if job:
                        all_jobs.append(job)

            # Layer 2 — DuckDuckGo + LinkedIn (rate-limited: 1 req/3s)
            if use_duckduckgo:
                linkedin_urls = await search_duckduckgo_linkedin_urls(
                    query=query,
                    session=session,
                    max_results=min(10, max_results),
                )
                bedrock = get_bedrock_client()
                for url in linkedin_urls:
                    job = await fetch_and_extract_job(url, bedrock)
                    if job:
                        all_jobs.append(job)
                    await asyncio.sleep(3)

            # Layer 3 — Google CSE → detected board configs
            if use_google_cse:
                cse_results = await search_google_cse(
                    query=query,
                    cse_key=getattr(settings, "GOOGLE_CSE_KEY", ""),
                    cse_id=getattr(settings, "GOOGLE_CSE_ID", ""),
                    session=session,
                    max_results=10,
                )
                if cse_results:
                    from apps.api.services.discovery import JobDiscoveryService
                    board_service = JobDiscoveryService()
                    seen_configs: set = set()
                    board_configs: List[Dict[str, str]] = []
                    for url, _ in cse_results:
                        config = _detect_board_from_url(url)
                        if config:
                            key = f"{config['source']}:{config.get('board_token') or config.get('company_id')}"
                            if key not in seen_configs:
                                seen_configs.add(key)
                                board_configs.append(config)

                    if board_configs:
                        board_result = await board_service.discover_and_store(
                            db=db,
                            configs=board_configs,
                            sqs_service=sqs_service,
                            dry_run=dry_run,
                        )
                        result.total_fetched += board_result.total_fetched
                        result.new_jobs += board_result.new_jobs
                        result.duplicates_skipped += board_result.duplicates_skipped
                        result.errors += board_result.errors
                        result.new_job_ids.extend(board_result.new_job_ids)
                        result.error_details.extend(board_result.error_details)

        # Apply max_results cap (Layers 1+2 only — Layer 3 is handled by board_service)
        result.total_fetched += len(all_jobs)
        all_jobs = all_jobs[:max_results]

        # Deduplicate + store
        for job in all_jobs:
            try:
                existing = await db.jobs.find_one({"job_hash": job.job_hash}, {"_id": 1})
                if existing:
                    result.duplicates_skipped += 1
                    continue

                if not dry_run:
                    doc = job.model_dump(by_alias=True, exclude={"id"})
                    insert_result = await db.jobs.insert_one(doc)
                    job_id = str(insert_result.inserted_id)
                    result.new_job_ids.append(job_id)

                    if sqs_service:
                        try:
                            await sqs_service.enqueue_job_for_scoring(job_id)
                        except Exception as sqs_err:
                            logger.warning(f"SQS enqueue failed for job {job_id}: {sqs_err}")
                else:
                    logger.info(f"[DRY RUN] Would insert: {job.title.raw} @ {job.company.name}")
                    result.new_job_ids.append("dry-run-id")

                result.new_jobs += 1

            except Exception as e:
                logger.error(f"Failed to store search job hash={job.job_hash[:8]}…: {e}")
                result.errors += 1
                result.error_details.append(str(e))

        logger.info(
            f"Search discovery complete: fetched={result.total_fetched} "
            f"new={result.new_jobs} dupes={result.duplicates_skipped} errors={result.errors}"
        )
        return result
