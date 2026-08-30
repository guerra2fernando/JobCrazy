"""
CareerAgent API — Profile Service

Business logic layer for candidate profile management.

Responsibilities:
  - get_profile(user_id): Fetch profile from MongoDB `profiles` collection.
  - upsert_profile(profile): Insert or replace profile with Fact Integrity validation.
  - delete_profile(user_id): Remove a profile document.
  - export_canonical_to_s3(user_id): Serialize profile to JSON and upload to S3.
  - get_canonical_from_s3(user_id): Download canonical.json from S3.

S3 canonical path:
  s3://{S3_BUCKET}/users/{user_id}/profile/canonical.json

Rule 1 enforcement:
  The upsert_profile method validates the UserProfileDocument before writing.
  Any profile with verified=False entries will raise ValueError and NOT be persisted.
"""

import asyncio
import json
import logging
from datetime import datetime, timezone
from functools import partial
from typing import Optional

import boto3
from botocore.exceptions import ClientError
from motor.motor_asyncio import AsyncIOMotorDatabase

from apps.api.config import get_settings
from apps.api.models.profile import UserProfileDocument

logger = logging.getLogger(__name__)


class ProfileService:
    """
    CRUD and canonical export service for UserProfileDocument.

    Args:
        db: AsyncIOMotorDatabase instance (injected from the FastAPI dependency).
    """

    COLLECTION = "profiles"

    def __init__(self, db: AsyncIOMotorDatabase) -> None:
        self._db = db
        self._collection = db[self.COLLECTION]
        self._settings = get_settings()
        self._s3_client = boto3.client("s3", region_name=self._settings.AWS_REGION)

    # ------------------------------------------------------------------
    # Read
    # ------------------------------------------------------------------

    async def get_profile(self, user_id: str) -> Optional[UserProfileDocument]:
        """
        Fetch a profile from MongoDB by user_id.

        Returns:
            UserProfileDocument if found, None otherwise.
        """
        logger.debug(f"Fetching profile for user_id={user_id!r}")
        doc = await self._collection.find_one({"id": user_id})
        if doc is None:
            logger.info(f"Profile not found for user_id={user_id!r}")
            return None

        # Remove MongoDB _id for Pydantic compatibility (or map via alias)
        doc["_id"] = str(doc.get("_id", ""))
        return UserProfileDocument.model_validate(doc)

    # ------------------------------------------------------------------
    # Write (with Rule 1 enforcement)
    # ------------------------------------------------------------------

    async def upsert_profile(self, profile: UserProfileDocument) -> UserProfileDocument:
        """
        Insert or replace a profile document.

        Enforces Rule 1 (Fact Integrity): The model_validator on UserProfileDocument
        has already run at construction time, but we call model_validate() once more
        to be explicit and ensure no bypass.

        Args:
            profile: Validated UserProfileDocument to persist.

        Returns:
            The saved profile with updated timestamps.

        Raises:
            ValueError: If the profile contains unverified achievements (Rule 1).
        """
        # Re-validate to be explicit about Rule 1 enforcement at the service layer
        profile = UserProfileDocument.model_validate(profile.model_dump(by_alias=True))

        doc = profile.to_mongo_dict()
        doc["updated_at"] = datetime.now(tz=timezone.utc)

        logger.info(f"Upserting profile for user_id={profile.id!r}...")
        result = await self._collection.replace_one(
            {"id": profile.id},
            doc,
            upsert=True,
        )

        logger.info(
            f"Profile upserted: matched={result.matched_count}, "
            f"modified={result.modified_count}, "
            f"upserted_id={result.upserted_id}"
        )
        return profile

    async def delete_profile(self, user_id: str) -> bool:
        """
        Delete a profile by user_id.

        Returns:
            True if a document was deleted, False if not found.
        """
        result = await self._collection.delete_one({"id": user_id})
        deleted = result.deleted_count > 0
        if deleted:
            logger.info(f"Deleted profile for user_id={user_id!r}")
        else:
            logger.warning(f"Delete requested but no profile found for user_id={user_id!r}")
        return deleted

    # ------------------------------------------------------------------
    # S3 Canonical Export
    # ------------------------------------------------------------------

    def _s3_canonical_key(self, user_id: str) -> str:
        return f"users/{user_id}/profile/canonical.json"

    async def export_canonical_to_s3(self, user_id: str) -> str:
        """
        Fetch the profile from MongoDB and export it as canonical.json to S3.

        The canonical JSON is the ground-truth fact file consumed by:
          - CV tailoring service
          - Fact checker validator
          - Browser agent's Never Guess evaluator

        Returns:
            The S3 URI of the uploaded file (s3://bucket/key).

        Raises:
            ValueError: If the profile is not found.
            ClientError: If the S3 upload fails.
        """
        profile = await self.get_profile(user_id)
        if profile is None:
            raise ValueError(f"Cannot export canonical JSON: profile not found for user_id={user_id!r}")

        canonical_json = profile.model_dump_json(indent=2, by_alias=False)
        s3_key = self._s3_canonical_key(user_id)
        bucket = self._settings.S3_BUCKET_NAME

        logger.info(f"Uploading canonical.json to s3://{bucket}/{s3_key}...")

        loop = asyncio.get_event_loop()
        put_fn = partial(
            self._s3_client.put_object,
            Bucket=bucket,
            Key=s3_key,
            Body=canonical_json.encode("utf-8"),
            ContentType="application/json",
            Metadata={
                "user_id": user_id,
                "schema_version": profile.schema_version,
                "exported_at": datetime.now(tz=timezone.utc).isoformat(),
            },
        )

        try:
            await loop.run_in_executor(None, put_fn)
        except ClientError as e:
            logger.error(f"S3 upload failed: {e}")
            raise

        s3_uri = f"s3://{bucket}/{s3_key}"
        logger.info(f"Canonical JSON exported to {s3_uri}")
        return s3_uri

    async def get_canonical_from_s3(self, user_id: str) -> UserProfileDocument:
        """
        Download canonical.json from S3 and parse it into a UserProfileDocument.

        Returns:
            Parsed UserProfileDocument from the canonical S3 file.

        Raises:
            ValueError: If the S3 object is not found.
            ClientError: If the S3 download fails.
        """
        s3_key = self._s3_canonical_key(user_id)
        bucket = self._settings.S3_BUCKET_NAME

        logger.info(f"Fetching canonical.json from s3://{bucket}/{s3_key}...")

        loop = asyncio.get_event_loop()
        get_fn = partial(self._s3_client.get_object, Bucket=bucket, Key=s3_key)

        try:
            response = await loop.run_in_executor(None, get_fn)
        except ClientError as e:
            if e.response["Error"]["Code"] == "NoSuchKey":
                raise ValueError(
                    f"Canonical JSON not found in S3 for user_id={user_id!r}. "
                    "Run export_canonical_to_s3() first."
                )
            raise

        body = response["Body"].read().decode("utf-8")
        data = json.loads(body)
        profile = UserProfileDocument.model_validate(data)
        logger.info(f"Canonical JSON loaded from S3 for user_id={user_id!r}")
        return profile
