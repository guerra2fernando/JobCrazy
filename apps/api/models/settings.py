"""
CareerAgent API — User Settings Models (Phase 7B)

Pydantic models for per-user discovery configuration and scheduling.
"""

from __future__ import annotations

from datetime import datetime, timezone
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator


class BoardConfig(BaseModel):
    """A single ATS job-board to crawl for this user."""

    source: str  # greenhouse | lever | ashby
    board_token: str


class SearchConfig(BaseModel):
    """Search-based (non-board) discovery settings."""

    enabled: bool = False
    use_serpapi: bool = True
    use_duckduckgo: bool = True
    use_google_cse: bool = False
    keyword_override: Optional[str] = None
    max_results: int = Field(default=50, ge=10, le=200)


class UserSettingsDocument(BaseModel):
    """
    Per-user discovery settings stored in the `user_settings` collection.

    `schedule_hours` controls automatic re-discovery:
      None  — manual trigger only
      6     — every 6 hours
      12    — every 12 hours
      24    — once per day
    """

    user_id: str
    board_configs: List[BoardConfig] = []
    search_config: SearchConfig = Field(default_factory=SearchConfig)
    schedule_hours: Optional[int] = Field(
        default=None,
        description="None=manual, 6=every 6h, 12=every 12h, 24=daily",
    )
    updated_at: datetime = Field(default_factory=lambda: datetime.now(timezone.utc))

    @field_validator("schedule_hours")
    @classmethod
    def validate_schedule_hours(cls, v: Optional[int]) -> Optional[int]:
        if v is not None and v not in {6, 12, 24}:
            raise ValueError("schedule_hours must be None, 6, 12, or 24")
        return v
