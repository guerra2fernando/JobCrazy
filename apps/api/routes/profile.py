"""
CareerAgent API — Profile REST Routes

Endpoints:
  GET    /api/v1/profile/me                — Fetch profile from MongoDB
  PUT    /api/v1/profile/me                — Full upsert with Rule 1 validation
  DELETE /api/v1/profile/me               — Delete a profile
  POST   /api/v1/profile/me/export        — Export canonical.json to S3
  GET    /api/v1/profile/me/canonical     — Fetch canonical.json from S3
  POST   /api/v1/profile/upload-resume    — Parse a resume file and return preview

All mutating endpoints validate the Fact Integrity Rule (Rule 1) before any
write operation touches MongoDB. Requests containing verified=False data will
receive a 422 Unprocessable Entity response.
"""

from __future__ import annotations

import asyncio
import io
import logging
from typing import Any, Dict, List

from fastapi import APIRouter, Depends, File, HTTPException, UploadFile, status
from motor.motor_asyncio import AsyncIOMotorDatabase
from pydantic import BaseModel

from apps.api.db.mongodb import get_database
from apps.api.dependencies import get_current_user
from apps.api.models.profile import UserProfileDocument
from apps.api.models.user import UserDocument
from apps.api.services.profile_service import ProfileService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/v1/profile", tags=["Profile"])


# ---------------------------------------------------------------------------
# Response Models
# ---------------------------------------------------------------------------


class ResumeUploadResponse(BaseModel):
    parsed: UserProfileDocument
    warnings: List[str]


# ---------------------------------------------------------------------------
# Dependency
# ---------------------------------------------------------------------------


def get_profile_service(db: AsyncIOMotorDatabase = Depends(get_database)) -> ProfileService:
    return ProfileService(db)


# ---------------------------------------------------------------------------
# Routes
# ---------------------------------------------------------------------------


@router.get(
    "/me",
    response_model=UserProfileDocument,
    summary="Get candidate profile",
)
async def get_profile(
    service: ProfileService = Depends(get_profile_service),
    current_user: UserDocument = Depends(get_current_user),
) -> UserProfileDocument:
    user_id = str(current_user.id)
    profile = await service.get_profile(user_id)
    if profile is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    return profile


@router.put(
    "/me",
    response_model=UserProfileDocument,
    summary="Upsert candidate profile",
)
async def upsert_profile(
    profile_data: UserProfileDocument,
    service: ProfileService = Depends(get_profile_service),
    current_user: UserDocument = Depends(get_current_user),
) -> UserProfileDocument:
    user_id = str(current_user.id)
    profile_data.id = user_id
    try:
        saved = await service.upsert_profile(profile_data)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(e))
    return saved


@router.delete("/me", summary="Delete candidate profile")
async def delete_profile(
    service: ProfileService = Depends(get_profile_service),
    current_user: UserDocument = Depends(get_current_user),
) -> Dict[str, Any]:
    user_id = str(current_user.id)
    deleted = await service.delete_profile(user_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Profile not found")
    return {"deleted": True, "user_id": user_id}


@router.post("/me/export", summary="Export canonical profile to S3")
async def export_canonical(
    service: ProfileService = Depends(get_profile_service),
    current_user: UserDocument = Depends(get_current_user),
) -> Dict[str, str]:
    user_id = str(current_user.id)
    try:
        s3_uri = await service.export_canonical_to_s3(user_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        logger.error(f"S3 export failed for user_id={user_id!r}: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"S3 export failed: {str(e)}",
        )
    return {"s3_uri": s3_uri, "user_id": user_id}


@router.get("/me/canonical", response_model=UserProfileDocument, summary="Fetch canonical profile from S3")
async def get_canonical(
    service: ProfileService = Depends(get_profile_service),
    current_user: UserDocument = Depends(get_current_user),
) -> UserProfileDocument:
    user_id = str(current_user.id)
    try:
        profile = await service.get_canonical_from_s3(user_id)
    except ValueError as e:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(e))
    except Exception as e:
        logger.error(f"S3 canonical fetch failed for user_id={user_id!r}: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"S3 fetch failed: {str(e)}",
        )
    return profile


@router.post(
    "/upload-resume",
    response_model=ResumeUploadResponse,
    summary="Parse a resume file (PDF, TXT, or Markdown)",
    description=(
        "Upload a resume file (.pdf, .txt, or .md). "
        "The file is parsed via Bedrock Claude Haiku and a preview UserProfileDocument "
        "is returned — nothing is written to MongoDB. "
        "The frontend should confirm the result before calling PUT /me."
    ),
)
async def upload_resume(
    file: UploadFile = File(..., description="Resume file (.pdf, .txt, or .md)"),
    current_user: UserDocument = Depends(get_current_user),
) -> ResumeUploadResponse:
    # ------------------------------------------------------------------
    # 1. Validate file extension
    # ------------------------------------------------------------------
    filename = file.filename or ""
    suffix = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    allowed = {"pdf", "txt", "md"}
    if suffix not in allowed:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported file type '.{suffix}'. Allowed: .pdf, .txt, .md",
        )

    # ------------------------------------------------------------------
    # 2. Read file bytes
    # ------------------------------------------------------------------
    contents = await file.read()

    # ------------------------------------------------------------------
    # 3. Extract text
    # ------------------------------------------------------------------
    raw_text: str = ""

    if suffix == "pdf":
        def _extract_pdf(data: bytes) -> str:
            import pdfplumber

            text_parts: List[str] = []
            with pdfplumber.open(io.BytesIO(data)) as pdf:
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        text_parts.append(page_text)
            return "\n".join(text_parts)

        raw_text = await asyncio.to_thread(_extract_pdf, contents)
    else:
        # .txt or .md — plain UTF-8
        try:
            raw_text = contents.decode("utf-8")
        except UnicodeDecodeError:
            raw_text = contents.decode("latin-1", errors="replace")

    # ------------------------------------------------------------------
    # 4. Guard against empty extraction
    # ------------------------------------------------------------------
    if not raw_text or not raw_text.strip():
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Could not extract text from file",
        )

    # ------------------------------------------------------------------
    # 5. Parse via LLM
    # ------------------------------------------------------------------
    from apps.api.services.profile_parser import ProfileParserService  # noqa: PLC0415

    try:
        parser = ProfileParserService()
        parsed_profile = await parser.parse_resume_text(
            raw_text=raw_text,
            user_id=str(current_user.id),
        )
    except ValueError as e:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=str(e),
        )
    except Exception as e:
        logger.error(f"Resume parse failed for user {current_user.id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Resume parsing service temporarily unavailable.",
        )

    # ------------------------------------------------------------------
    # 6. Build warnings list for low-confidence fields
    # ------------------------------------------------------------------
    warnings: List[str] = []

    if parsed_profile.full_name == "Unknown Candidate":
        warnings.append("Could not extract full name")
    if parsed_profile.email and parsed_profile.email.endswith("@placeholder.local"):
        warnings.append("Could not extract email")
    if parsed_profile.phone == "Not provided":
        warnings.append("Could not extract phone number")
    if parsed_profile.location == "Not specified":
        warnings.append("Could not extract location")
    if not parsed_profile.work_experiences:
        warnings.append("No work experience entries found")
    if not parsed_profile.skills:
        warnings.append("No skills found")

    # ------------------------------------------------------------------
    # 7. Return preview — caller decides whether to persist
    # ------------------------------------------------------------------
    return ResumeUploadResponse(parsed=parsed_profile, warnings=warnings)
