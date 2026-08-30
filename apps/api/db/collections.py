"""
CareerAgent API — MongoDB Collection Indexes & JSON Schema Validators

Called once at application startup via ensure_indexes().
Creates all required indexes and applies MongoDB collection-level
JSON Schema validation for the profiles collection (Rule 1 enforcement at the DB layer).
"""

import logging
from motor.motor_asyncio import AsyncIOMotorDatabase

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# MongoDB JSON Schema for the profiles collection
# ---------------------------------------------------------------------------

PROFILES_JSON_SCHEMA = {
    "$jsonSchema": {
        "bsonType": "object",
        "required": ["id", "full_name", "email", "phone", "location", "preferences"],
        "properties": {
            "id": {
                "bsonType": "string",
                "description": "Application-level user ID — required string.",
            },
            "full_name": {
                "bsonType": "string",
                "minLength": 1,
                "description": "Candidate full name — required non-empty string.",
            },
            "email": {
                "bsonType": "string",
                "description": "Candidate email address.",
            },
            "phone": {
                "bsonType": "string",
                "description": "Candidate phone number.",
            },
            "location": {
                "bsonType": "string",
                "description": "Candidate primary location.",
            },
            "schema_version": {
                "bsonType": "string",
                "description": "Profile schema version string.",
            },
            "work_experiences": {
                "bsonType": "array",
                "items": {
                    "bsonType": "object",
                    "required": ["id", "company", "title", "verified"],
                    "properties": {
                        "verified": {
                            "bsonType": "bool",
                            "description": "Fact Integrity Rule: must be boolean.",
                        },
                        "achievements": {
                            "bsonType": "array",
                            "items": {
                                "bsonType": "object",
                                "required": ["text", "verified"],
                                "properties": {
                                    "verified": {
                                        "bsonType": "bool",
                                        "description": "Achievement verified flag — must be boolean.",
                                    },
                                },
                            },
                        },
                    },
                },
            },
        },
    }
}


# ---------------------------------------------------------------------------
# ensure_indexes — called at startup
# ---------------------------------------------------------------------------

async def ensure_indexes(db: AsyncIOMotorDatabase) -> None:
    """
    Create all required indexes and apply MongoDB JSON Schema validators.

    This function is idempotent — safe to call on every application startup.
    Existing indexes and validators are replaced/updated only if they differ.
    """
    logger.info("Ensuring MongoDB indexes and collection validators...")

    # -----------------------------------------------------------------------
    # profiles collection
    # -----------------------------------------------------------------------
    try:
        await db.command({
            "collMod": "profiles",
            "validator": PROFILES_JSON_SCHEMA,
            "validationLevel": "moderate",   # Only validates new/updated docs
            "validationAction": "error",      # Reject invalid documents
        })
        logger.info("  profiles: JSON Schema validator updated.")
    except Exception:
        # Collection may not exist yet — create it with validator
        try:
            await db.create_collection(
                "profiles",
                validator=PROFILES_JSON_SCHEMA,
                validationLevel="moderate",
                validationAction="error",
            )
            logger.info("  profiles: Collection created with JSON Schema validator.")
        except Exception as e:
            logger.warning(f"  profiles: Could not apply validator ({e}). Continuing...")

    await db["profiles"].create_index(
        [("id", 1)],
        unique=True,
        name="idx_profiles_id_unique",
        background=True,
    )
    logger.info("  profiles: unique index on 'id' ensured.")

    # -----------------------------------------------------------------------
    # jobs collection
    # -----------------------------------------------------------------------
    await db["jobs"].create_index(
        [("job_hash", 1)],
        unique=True,
        name="idx_jobs_hash_unique",
        background=True,
    )
    await db["jobs"].create_index(
        [("status", 1), ("discovered_at", -1)],
        name="idx_jobs_status_discovered",
        background=True,
    )
    # Compound index for normalized company + title lookups
    await db["jobs"].create_index(
        [("company.normalized_name", 1), ("title.normalized", 1)],
        name="idx_jobs_company_title_normalized",
        background=True,
    )
    # Source + status index for platform-specific queries
    await db["jobs"].create_index(
        [("source", 1), ("status", 1)],
        name="idx_jobs_source_status",
        background=True,
    )
    # discovered_at descending for the default API sort
    await db["jobs"].create_index(
        [("discovered_at", -1)],
        name="idx_jobs_discovered_at",
        background=True,
    )
    logger.info("  jobs: indexes ensured (job_hash unique, status+discovered, company+title, source+status, discovered_at).")

    # -----------------------------------------------------------------------
    # applications collection
    # -----------------------------------------------------------------------
    await db["applications"].create_index(
        [("user_id", 1), ("job_id", 1)],
        unique=True,
        name="idx_applications_user_job_unique",
        background=True,
    )
    await db["applications"].create_index(
        [("status", 1)],
        name="idx_applications_status",
        background=True,
    )
    await db["applications"].create_index(
        [("user_id", 1), ("status", 1), ("created_at", -1)],
        name="idx_applications_user_status_created",
        background=True,
    )
    logger.info("  applications: indexes ensured (user+job unique, status, user+status+created).")

    # -----------------------------------------------------------------------
    # job_scores collection
    # -----------------------------------------------------------------------
    await db["job_scores"].create_index(
        [("job_id", 1)],
        unique=True,
        name="idx_job_scores_job_id_unique",
        background=True,
    )
    await db["job_scores"].create_index(
        [("score", -1)],
        name="idx_job_scores_score_desc",
        background=True,
    )
    await db["job_scores"].create_index(
        [("scored_at", -1)],
        name="idx_job_scores_scored_at",
        background=True,
    )
    logger.info("  job_scores: indexes ensured (job_id unique, score desc, scored_at).")

    # -----------------------------------------------------------------------
    # review_items collection
    # -----------------------------------------------------------------------
    await db["review_items"].create_index(
        [("application_id", 1), ("status", 1)],
        name="idx_review_items_application_status",
        background=True,
    )
    await db["review_items"].create_index(
        [("status", 1), ("created_at", 1)],
        name="idx_review_items_status_created",
        background=True,
    )
    logger.info("  review_items: indexes ensured (application+status, status+created).")

    # -----------------------------------------------------------------------
    # browser_sessions collection
    # -----------------------------------------------------------------------
    await db["browser_sessions"].create_index(
        [("application_id", 1)],
        name="idx_browser_sessions_application",
        background=True,
    )
    await db["browser_sessions"].create_index(
        [("created_at", -1)],
        name="idx_browser_sessions_created",
        background=True,
    )
    logger.info("  browser_sessions: indexes ensured.")

    # -----------------------------------------------------------------------
    # users collection
    # -----------------------------------------------------------------------
    await db["users"].create_index([("email", 1)], unique=True, name="idx_users_email_unique", background=True)
    logger.info("  users: unique index on 'email' ensured.")

    # -----------------------------------------------------------------------
    # refresh_tokens collection
    # -----------------------------------------------------------------------
    await db["refresh_tokens"].create_index([("token", 1)], unique=True, name="idx_refresh_tokens_token_unique", background=True)
    await db["refresh_tokens"].create_index([("user_id", 1)], name="idx_refresh_tokens_user_id", background=True)
    logger.info("  refresh_tokens: indexes ensured.")

    # -----------------------------------------------------------------------
    # password_reset_tokens collection
    # -----------------------------------------------------------------------
    await db["password_reset_tokens"].create_index([("token", 1)], unique=True, name="idx_password_reset_tokens_token_unique", background=True)
    logger.info("  password_reset_tokens: indexes ensured.")

    # -----------------------------------------------------------------------
    # user_settings collection
    # -----------------------------------------------------------------------
    await db["user_settings"].create_index(
        [("user_id", 1)],
        unique=True,
        name="idx_user_settings_user_id_unique",
        background=True,
    )
    logger.info("  user_settings: unique index on 'user_id' ensured.")

    logger.info("All MongoDB indexes and validators applied successfully.")
