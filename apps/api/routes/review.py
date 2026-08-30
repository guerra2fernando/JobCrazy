"""
CareerAgent API — Review Queue Routes (Phase 6)

Endpoints:
  GET  /api/v1/review                    — List pending UNKNOWN_ANSWER items for current user
  POST /api/v1/review/{item_id}/resolve  — Submit answer, optionally save to profile.custom_qa_facts
  POST /api/v1/review/{item_id}/skip     — Mark item SKIPPED
"""
from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Optional

from bson import ObjectId
from fastapi import APIRouter, Depends, HTTPException, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel

from apps.api.db.mongodb import get_database
from apps.api.dependencies import get_current_user
from apps.api.models.user import UserDocument

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/review", tags=["Review"])


class ResolveRequest(BaseModel):
    answer: str
    remember_for_future: bool = True


class ReviewItemOut(BaseModel):
    id: str
    application_id: str
    job_id: str
    company: str
    job_title: str
    question_text: str
    question_context: Optional[str] = None
    field_type: str
    status: str
    user_provided_answer: Optional[str] = None
    remember_for_future: bool
    created_at: str
    resolved_at: Optional[str] = None


def _doc_to_out(doc: dict) -> ReviewItemOut:
    return ReviewItemOut(
        id=str(doc["_id"]),
        application_id=doc.get("application_id", ""),
        job_id=doc.get("job_id", ""),
        company=doc.get("company", ""),
        job_title=doc.get("job_title", ""),
        question_text=doc.get("question_text", ""),
        question_context=doc.get("question_context"),
        field_type=doc.get("field_type", "text"),
        status=doc.get("status", "UNKNOWN_ANSWER"),
        user_provided_answer=doc.get("user_provided_answer"),
        remember_for_future=doc.get("remember_for_future", True),
        created_at=str(doc.get("created_at", "")),
        resolved_at=str(doc["resolved_at"]) if doc.get("resolved_at") else None,
    )


@router.get("", response_model=list[ReviewItemOut])
async def list_review_items(
    current_user: UserDocument = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> list[ReviewItemOut]:
    user_id = str(current_user.id)
    cursor = db["review_items"].find({"user_id": user_id, "status": "UNKNOWN_ANSWER"}).sort("created_at", 1)
    docs = await cursor.to_list(length=100)
    return [_doc_to_out(doc) for doc in docs]


@router.post("/{item_id}/resolve", response_model=ReviewItemOut)
async def resolve_item(
    item_id: str,
    body: ResolveRequest,
    current_user: UserDocument = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> ReviewItemOut:
    if not ObjectId.is_valid(item_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid item_id")

    user_id = str(current_user.id)
    doc = await db["review_items"].find_one({"_id": ObjectId(item_id), "user_id": user_id})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review item not found")

    now = datetime.now(timezone.utc)
    await db["review_items"].update_one(
        {"_id": ObjectId(item_id)},
        {"$set": {
            "status": "RESOLVED",
            "user_provided_answer": body.answer,
            "remember_for_future": body.remember_for_future,
            "resolved_at": now,
        }},
    )

    if body.remember_for_future:
        question_text = doc.get("question_text", "")
        await db["profiles"].update_one(
            {"id": user_id},
            {"$set": {f"custom_qa_facts.{question_text}": body.answer}},
        )

    updated = await db["review_items"].find_one({"_id": ObjectId(item_id)})
    return _doc_to_out(updated)


@router.post("/{item_id}/skip", response_model=ReviewItemOut)
async def skip_item(
    item_id: str,
    current_user: UserDocument = Depends(get_current_user),
    db: AsyncIOMotorDatabase = Depends(get_database),
) -> ReviewItemOut:
    if not ObjectId.is_valid(item_id):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid item_id")

    user_id = str(current_user.id)
    doc = await db["review_items"].find_one({"_id": ObjectId(item_id), "user_id": user_id})
    if not doc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Review item not found")

    now = datetime.now(timezone.utc)
    await db["review_items"].update_one(
        {"_id": ObjectId(item_id)},
        {"$set": {"status": "SKIPPED", "resolved_at": now}},
    )

    updated = await db["review_items"].find_one({"_id": ObjectId(item_id)})
    return _doc_to_out(updated)
