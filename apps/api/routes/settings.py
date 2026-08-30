"""
CareerAgent API — Discovery Settings Routes (Phase 7B)

Endpoints:
  GET  /api/v1/settings/discovery  — Retrieve the current user's discovery settings
  PUT  /api/v1/settings/discovery  — Upsert discovery settings and reschedule if needed
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pymongo import ReturnDocument

from apps.api.db.mongodb import get_database
from apps.api.dependencies import get_current_user
from apps.api.models.settings import UserSettingsDocument
from apps.api.models.user import UserDocument
from apps.api.services.scheduler import update_user_schedule

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/settings", tags=["Settings"])


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get(
    "/discovery",
    response_model=UserSettingsDocument,
    summary="Get discovery settings",
    description="Returns the current user's discovery configuration. Returns defaults if no settings have been saved yet.",
)
async def get_discovery_settings(
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserDocument = Depends(get_current_user),
) -> UserSettingsDocument:
    user_id = str(current_user.id)
    doc = await db.user_settings.find_one({"user_id": user_id})
    if doc is None:
        return UserSettingsDocument(user_id=user_id)
    # Strip MongoDB internal _id before validation
    doc.pop("_id", None)
    return UserSettingsDocument.model_validate(doc)


@router.put(
    "/discovery",
    response_model=UserSettingsDocument,
    summary="Upsert discovery settings",
    description=(
        "Save (create or replace) the current user's discovery configuration. "
        "Updates the APScheduler job immediately — the next scheduled run will "
        "use the new settings."
    ),
)
async def upsert_discovery_settings(
    body: UserSettingsDocument,
    db: AsyncIOMotorDatabase = Depends(get_database),
    current_user: UserDocument = Depends(get_current_user),
) -> UserSettingsDocument:
    user_id = str(current_user.id)

    # Enforce that the stored document always belongs to the authenticated user.
    body.user_id = user_id
    body.updated_at = datetime.now(timezone.utc)

    doc_dict = body.model_dump()

    try:
        updated_doc = await db.user_settings.find_one_and_replace(
            {"user_id": user_id},
            doc_dict,
            upsert=True,
            return_document=ReturnDocument.AFTER,
        )
    except Exception as e:
        logger.error(f"Failed to upsert user_settings for user {user_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Could not save discovery settings.",
        )

    # Reschedule (or remove) the APScheduler job for this user.
    try:
        update_user_schedule(user_id, body.schedule_hours)
    except Exception as e:
        # Scheduler errors are non-fatal — settings are already persisted.
        logger.warning(f"Scheduler update failed for user {user_id}: {e}")

    updated_doc.pop("_id", None)
    return UserSettingsDocument.model_validate(updated_doc)
