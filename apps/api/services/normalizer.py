"""
CareerAgent API — Job Normalizer (Phase 3)

Converts raw API responses from Greenhouse, Lever, Ashby, and generic
sources into the canonical `JobDocument` format.

Key responsibilities:
  1. Normalize text fields (lowercase, strip whitespace & special chars)
  2. Compute SHA-256 deduplication hash: SHA256(company:title:location)
  3. Map platform-specific JSON payloads → `JobDocument`

Deduplication Hash Rule (from master spec §4):
    raw_key = f"{normalize(company)}:{normalize(title)}:{normalize(location)}"
    job_hash = SHA256(raw_key.encode("utf-8")).hexdigest()
"""

from __future__ import annotations

import hashlib
import logging
import re
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional
from urllib.parse import urlparse

from apps.api.models.job import (
    JobCompany,
    JobCompensation,
    JobDocument,
    JobLocation,
    JobSource,
    JobStatus,
    JobTitle,
    PayPeriod,
)

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Text normalization helpers
# ---------------------------------------------------------------------------

def normalize_text(text: str) -> str:
    """
    Normalize a text string for hashing / indexing.
    Converts to lowercase, strips whitespace, removes all non-alphanumeric chars.

    Example:
        normalize_text("Stripe, Inc.")  →  "stripeinc"
    """
    text = text.lower().strip()
    return re.sub(r"[^a-z0-9]", "", text)


def normalize_title(title: str) -> str:
    """
    Normalize a job title for compound indexing.
    Keeps spaces but lower-cases and strips leading/trailing whitespace.

    Example:
        normalize_title("  Senior Backend Engineer (II)  ")  →  "senior backend engineer ii"
    """
    title = title.lower().strip()
    # Replace special chars (parens, slashes, etc.) with space, collapse whitespace
    title = re.sub(r"[^a-z0-9\s]", " ", title)
    return re.sub(r"\s+", " ", title).strip()


def compute_job_hash(company: str, title: str, location: str) -> str:
    """
    Rule 4 Safeguard: SHA-256 Deduplication Hash.

    Hash computed over normalized (company, title, location) triple.
    Any two jobs with the same normalized triple will produce the same hash
    and the second will be silently skipped as a duplicate.

    Args:
        company:  Raw company name (e.g. "Stripe, Inc.")
        title:    Raw job title (e.g. "Senior Backend Engineer")
        location: Raw location string (e.g. "San Francisco, CA or Remote")

    Returns:
        64-character lowercase hex SHA-256 string.
    """
    raw_key = f"{normalize_text(company)}:{normalize_text(title)}:{normalize_text(location)}"
    return hashlib.sha256(raw_key.encode("utf-8")).hexdigest()


def _extract_salary(
    salary_min: Any,
    salary_max: Any,
    currency: str = "USD",
    pay_period: str = "yearly",
) -> Optional[JobCompensation]:
    """Try to build a JobCompensation from raw salary values."""
    try:
        min_val = float(salary_min) if salary_min else None
        max_val = float(salary_max) if salary_max else None
        if min_val is None and max_val is None:
            return None
        period = PayPeriod.HOURLY if "hour" in pay_period.lower() else PayPeriod.YEARLY
        return JobCompensation(
            salary_min=min_val,
            salary_max=max_val,
            currency=currency.upper() if currency else "USD",
            pay_period=period,
        )
    except Exception:
        return None


def _parse_location(raw_location: str) -> JobLocation:
    """
    Best-effort parser for a raw location string.
    Extracts city, state, country and sets is_remote flag.
    """
    is_remote = bool(re.search(r"\bremote\b", raw_location, re.IGNORECASE))
    city = state = country = None

    # Try "City, STATE, Country" or "City, STATE"
    parts = [p.strip() for p in raw_location.split(",")]
    if len(parts) >= 3:
        city, state, country = parts[0], parts[1], parts[2]
    elif len(parts) == 2:
        city, state = parts[0], parts[1]
    elif len(parts) == 1 and not is_remote:
        country = parts[0]

    return JobLocation(
        raw=raw_location,
        city=city,
        state=state,
        country=country,
        is_remote=is_remote,
    )


def _extract_domain(url: str) -> Optional[str]:
    """Extract the domain from a URL string."""
    try:
        parsed = urlparse(url)
        return parsed.netloc.lstrip("www.") or None
    except Exception:
        return None


def _strip_html(text: str) -> str:
    """Remove HTML tags from a string."""
    return re.sub(r"<[^>]+>", " ", text).strip()


def _parse_requirements(description: str) -> List[str]:
    """
    Naive requirement extraction: find bullet-list items in the description.
    Returns up to 20 non-empty stripped lines that look like requirements.
    """
    lines = [l.strip().lstrip("-•*·▪‣◦▸▹►✓✗") .strip() for l in description.splitlines()]
    reqs = [l for l in lines if 10 < len(l) < 300]
    return reqs[:20]


# ---------------------------------------------------------------------------
# Platform-specific normalizers
# ---------------------------------------------------------------------------

def normalize_greenhouse_job(raw: Dict[str, Any], board_token: str = "") -> JobDocument:
    """
    Normalize a Greenhouse Jobs API response item.

    API reference: https://developers.greenhouse.io/job-board.html
    Example endpoint: GET https://boards-api.greenhouse.io/v1/boards/{token}/jobs?content=true

    Raw keys used:
        id, title, location.name, content (HTML description),
        metadata, updated_at, absolute_url, departments, offices
    """
    raw_company = raw.get("company_name") or board_token
    raw_title = raw.get("title", "Unknown Title")
    location_obj = raw.get("location") or {}
    raw_location = location_obj.get("name", "Remote")

    job_hash = compute_job_hash(raw_company, raw_title, raw_location)

    description_html = raw.get("content", "")
    description_text = _strip_html(description_html)

    url = raw.get("absolute_url", "")

    # Greenhouse offices list for location fallback
    if not raw_location or raw_location == "Unknown":
        offices = raw.get("offices", [])
        if offices:
            raw_location = offices[0].get("name", "Remote")

    # Departments for industry hint
    departments = raw.get("departments", [])
    industry = departments[0]["name"] if departments else None

    posted_at = None
    updated_str = raw.get("updated_at")
    if updated_str:
        try:
            posted_at = datetime.fromisoformat(updated_str.replace("Z", "+00:00"))
        except Exception:
            pass

    return JobDocument(
        job_hash=job_hash,
        source=JobSource.GREENHOUSE,
        source_job_id=str(raw.get("id", "")),
        url=url,
        company=JobCompany(
            name=raw_company,
            normalized_name=normalize_text(raw_company),
            domain=_extract_domain(url),
            industry=industry,
        ),
        title=JobTitle(raw=raw_title, normalized=normalize_title(raw_title)),
        location=_parse_location(raw_location),
        description=description_text,
        requirements=_parse_requirements(description_text),
        posted_at=posted_at,
        status=JobStatus.DISCOVERED,
    )


def normalize_lever_job(raw: Dict[str, Any], company_id: str = "") -> JobDocument:
    """
    Normalize a Lever Postings API response item.

    API reference: https://hire.lever.co/developer/postings
    Example endpoint: GET https://api.lever.co/v0/postings/{company}

    Raw keys used:
        id, text (title), categories.location, categories.team,
        descriptionPlain, applyUrl, hostedUrl, createdAt
    """
    raw_company = company_id.replace("-", " ").title() or "Unknown Company"
    raw_title = raw.get("text", "Unknown Title")

    categories = raw.get("categories") or {}
    raw_location = categories.get("location") or categories.get("allLocations", ["Remote"])[0] if "allLocations" in categories else "Remote"
    if isinstance(raw_location, list):
        raw_location = raw_location[0] if raw_location else "Remote"

    job_hash = compute_job_hash(raw_company, raw_title, raw_location)

    description_plain = raw.get("descriptionPlain") or _strip_html(raw.get("description", ""))
    url = raw.get("hostedUrl") or raw.get("applyUrl", "")

    team = categories.get("team", "")
    department = categories.get("department", "")
    industry = department or team or None

    posted_at = None
    created_at_ms = raw.get("createdAt")
    if created_at_ms:
        try:
            posted_at = datetime.fromtimestamp(created_at_ms / 1000, tz=timezone.utc)
        except Exception:
            pass

    # Lever salary is rarely in the public API; attempt anyway
    compensation = None
    salary_range = raw.get("salaryRange") or {}
    if salary_range:
        compensation = _extract_salary(
            salary_range.get("min"),
            salary_range.get("max"),
            salary_range.get("currency", "USD"),
        )

    return JobDocument(
        job_hash=job_hash,
        source=JobSource.LEVER,
        source_job_id=str(raw.get("id", "")),
        url=url,
        company=JobCompany(
            name=raw_company,
            normalized_name=normalize_text(raw_company),
            domain=_extract_domain(url),
            industry=industry,
        ),
        title=JobTitle(raw=raw_title, normalized=normalize_title(raw_title)),
        location=_parse_location(raw_location),
        compensation=compensation,
        description=description_plain,
        requirements=_parse_requirements(description_plain),
        posted_at=posted_at,
        status=JobStatus.DISCOVERED,
    )


def normalize_ashby_job(raw: Dict[str, Any], company_id: str = "") -> JobDocument:
    """
    Normalize an Ashby Job Board API response item.

    API reference: https://developers.ashbyhq.com/reference/jobboardpublicapi_listatsjobs
    Example endpoint: POST https://api.ashbyhq.com/jobPosting.list

    Raw keys used:
        id, title, location (string), descriptionPlain or description,
        applicationLink, publishedDate, department.name
    """
    raw_company = company_id.replace("-", " ").title() or "Unknown Company"
    raw_title = raw.get("title", "Unknown Title")
    raw_location = raw.get("location") or raw.get("locationName") or "Remote"

    job_hash = compute_job_hash(raw_company, raw_title, raw_location)

    description_plain = raw.get("descriptionPlain") or _strip_html(raw.get("description", ""))
    url = raw.get("applicationLink") or raw.get("jobPostingUrl", "")

    department_obj = raw.get("department") or {}
    industry = department_obj.get("name") if isinstance(department_obj, dict) else None

    posted_at = None
    published_str = raw.get("publishedDate")
    if published_str:
        try:
            posted_at = datetime.fromisoformat(published_str.replace("Z", "+00:00"))
        except Exception:
            pass

    # Compensation from Ashby (if available)
    compensation = None
    comp_range = raw.get("compensationTierSummary") or raw.get("salaryRange") or {}
    if isinstance(comp_range, dict) and comp_range:
        compensation = _extract_salary(
            comp_range.get("minValue"),
            comp_range.get("maxValue"),
            comp_range.get("currency", "USD"),
        )

    return JobDocument(
        job_hash=job_hash,
        source=JobSource.ASHBY,
        source_job_id=str(raw.get("id", "")),
        url=url,
        company=JobCompany(
            name=raw_company,
            normalized_name=normalize_text(raw_company),
            domain=_extract_domain(url),
            industry=industry,
        ),
        title=JobTitle(raw=raw_title, normalized=normalize_title(raw_title)),
        location=_parse_location(raw_location),
        compensation=compensation,
        description=description_plain,
        requirements=_parse_requirements(description_plain),
        posted_at=posted_at,
        status=JobStatus.DISCOVERED,
    )


def normalize_generic_job(raw: Dict[str, Any], source: str = "direct") -> JobDocument:
    """
    Normalize a generic / fallback job dict.

    Expected keys (flexible, best-effort):
        company, title, location, description, url, salary_min, salary_max,
        currency, posted_at, source_job_id
    """
    raw_company = raw.get("company", "Unknown Company")
    raw_title = raw.get("title", "Unknown Title")
    raw_location = raw.get("location", "Remote")

    job_hash = compute_job_hash(raw_company, raw_title, raw_location)

    description = raw.get("description", "")
    url = raw.get("url", "")

    posted_at = None
    posted_str = raw.get("posted_at")
    if posted_str:
        try:
            posted_at = datetime.fromisoformat(str(posted_str).replace("Z", "+00:00"))
        except Exception:
            pass

    compensation = _extract_salary(
        raw.get("salary_min"),
        raw.get("salary_max"),
        raw.get("currency", "USD"),
    )

    try:
        job_source = JobSource(source.lower())
    except ValueError:
        job_source = JobSource.DIRECT

    return JobDocument(
        job_hash=job_hash,
        source=job_source,
        source_job_id=str(raw.get("source_job_id", "")),
        url=url,
        company=JobCompany(
            name=raw_company,
            normalized_name=normalize_text(raw_company),
            domain=_extract_domain(url),
        ),
        title=JobTitle(raw=raw_title, normalized=normalize_title(raw_title)),
        location=_parse_location(raw_location),
        compensation=compensation,
        description=description,
        requirements=_parse_requirements(description),
        posted_at=posted_at,
        status=JobStatus.DISCOVERED,
    )
