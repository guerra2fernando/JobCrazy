"""
CareerAgent — Seed Profile Script (Phase 2 enhanced)

Usage:
  # Seed hardcoded demo profile (no AWS needed)
  python scripts/seed_profile.py

  # Parse a plain-text resume via Bedrock Claude Haiku and seed it
  python scripts/seed_profile.py --from-text path/to/resume.txt

  # Seed demo profile AND export canonical.json to S3
  python scripts/seed_profile.py --export-s3

  # Full flow: parse resume + seed + export to S3
  python scripts/seed_profile.py --from-text resume.txt --export-s3

  # Use a custom user_id
  python scripts/seed_profile.py --user-id my_user_id

  # Use a custom MongoDB URI / DB name
  MONGODB_URI='<your MongoDB URI>' python scripts/seed_profile.py

Flags:
  --from-text <path>   Path to a plain-text resume file to parse via Bedrock
  --export-s3          After seeding, export canonical.json to S3
  --user-id <id>       Override the user_id (default: 'default_user')
  --dry-run            Parse (if --from-text) and validate but do NOT write to MongoDB
"""

import argparse
import asyncio
import logging
import os
import sys
from pathlib import Path

# Add root directory to sys.path
root_dir = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(root_dir))

from motor.motor_asyncio import AsyncIOMotorClient
from apps.api.models.profile import (
    Achievement,
    Certification,
    CandidatePreferences,
    Education,
    UserProfileDocument,
    WorkAuthorization,
    WorkExperience,
)

logging.basicConfig(level=logging.INFO, format="%(levelname)s | %(message)s")
logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Hardcoded Demo Profile (Phase 1 baseline, Rule 1 compliant)
# ---------------------------------------------------------------------------

def build_demo_profile(user_id: str) -> UserProfileDocument:
    """Build the verified demo profile for Alex Vance."""
    return UserProfileDocument(
        id=user_id,
        full_name="Alex Vance",
        email="alex.vance@example.com",
        phone="+1 (555) 019-2834",
        linkedin_url="https://linkedin.com/in/alexvance-dev",
        github_url="https://github.com/alexvance",
        portfolio_url="https://alexvance.dev",
        location="San Francisco, CA",
        summary=(
            "Senior Staff Software Engineer with 7+ years building high-throughput async "
            "microservices on AWS. Deep expertise in FastAPI, MongoDB Atlas, ECS Fargate, "
            "SQS queue architectures, and Infrastructure-as-Code with Terraform."
        ),
        work_experiences=[
            WorkExperience(
                id="exp-1",
                company="CloudScale Systems",
                title="Senior Staff Software Engineer",
                location="San Francisco, CA",
                start_date="2022-03",
                end_date=None,
                is_current=True,
                achievements=[
                    Achievement(
                        text="Architected high-throughput async FastAPI microservices handling 45,000 requests/sec with 99.99% availability.",
                        verified=True,
                        source="resume_pdf_2024",
                        metrics=["45,000 requests/sec", "99.99% availability"],
                    ),
                    Achievement(
                        text="Designed MongoDB Atlas sharded database clusters reducing query p99 latency from 140ms to 12ms.",
                        verified=True,
                        source="resume_pdf_2024",
                        metrics=["140ms", "12ms"],
                    ),
                    Achievement(
                        text="Implemented AWS ECS Fargate autoscaling workloads using SQS message queue backlog metrics.",
                        verified=True,
                        source="resume_pdf_2024",
                        metrics=[],
                    ),
                ],
                technologies=["Python", "FastAPI", "MongoDB Atlas", "AWS ECS", "AWS SQS", "Docker", "Terraform"],
                verified=True,
            ),
            WorkExperience(
                id="exp-2",
                company="DataNexus Analytics",
                title="Senior Backend Engineer",
                location="Remote",
                start_date="2019-06",
                end_date="2022-02",
                is_current=False,
                achievements=[
                    Achievement(
                        text="Built distributed Python ETL pipelines processing 2TB daily event streams via AWS SQS and S3.",
                        verified=True,
                        source="resume_pdf_2024",
                        metrics=["2TB daily"],
                    ),
                    Achievement(
                        text="Automated Terraform infrastructure provisioning across multi-region AWS environments.",
                        verified=True,
                        source="resume_pdf_2024",
                        metrics=[],
                    ),
                ],
                technologies=["Python", "AWS S3", "AWS EventBridge", "Terraform", "PostgreSQL"],
                verified=True,
            ),
        ],
        education=[
            Education(
                id="edu-1",
                institution="University of California, Berkeley",
                degree="Bachelor of Science",
                field_of_study="Computer Science",
                start_year=2015,
                end_year=2019,
                gpa="3.85",
                verified=True,
            )
        ],
        certifications=[
            Certification(
                id="cert-1",
                name="AWS Certified Solutions Architect – Professional",
                issuing_organization="Amazon Web Services",
                issue_date="2023-05",
                credential_id="AWS-PAS-982143",
                verified=True,
            )
        ],
        skills=[
            "Python", "FastAPI", "AsyncIO", "MongoDB Atlas", "AWS ECS", "AWS SQS", "AWS S3",
            "Terraform", "Docker", "Next.js", "TypeScript", "Tailwind CSS", "Playwright", "Claude Bedrock",
        ],
        preferences=CandidatePreferences(
            target_titles=["Staff Software Engineer", "Principal Backend Engineer", "Lead Python Engineer"],
            desired_locations=["San Francisco, CA", "Remote"],
            remote_preference="hybrid",
            min_salary=190000,
            max_salary=250000,
            target_industries=["Cloud Infrastructure", "Artificial Intelligence", "Developer Tools"],
            work_authorization=WorkAuthorization(
                status="US Citizen",
                country="United States",
                requires_sponsorship=False,
            ),
            max_applications_per_day=10,
        ),
        custom_qa_facts={
            "Do you require visa sponsorship now or in the future?": "No",
            "Are you willing to undergo a background check?": "Yes",
            "Are you legally authorized to work in the United States?": "Yes",
        },
    )


# ---------------------------------------------------------------------------
# Core seed logic
# ---------------------------------------------------------------------------

async def seed_profile(
    profile: UserProfileDocument,
    mongodb_uri: str,
    db_name: str,
    dry_run: bool = False,
) -> None:
    """Persist a profile to MongoDB (or just validate in dry-run mode)."""
    if dry_run:
        logger.info("[DRY RUN] Profile validated successfully. No data written to MongoDB.")
        logger.info(f"  Name:      {profile.full_name}")
        logger.info(f"  Email:     {profile.email}")
        logger.info(f"  Location:  {profile.location}")
        logger.info(f"  Experiences: {len(profile.work_experiences)}")
        logger.info(f"  Education:   {len(profile.education)}")
        logger.info(f"  Skills:      {len(profile.skills)}")
        return

    logger.info(f"Connecting to MongoDB at {mongodb_uri.split('@')[-1] if '@' in mongodb_uri else mongodb_uri}...")
    client = AsyncIOMotorClient(mongodb_uri)
    db = client[db_name]

    try:
        result = await db["profiles"].replace_one(
            {"id": profile.id},
            profile.to_mongo_dict(),
            upsert=True,
        )
        logger.info(
            f"✓ Profile seeded for '{profile.full_name}' (id={profile.id!r}). "
            f"matched={result.matched_count}, modified={result.modified_count}, "
            f"upserted_id={result.upserted_id}"
        )
    except Exception as e:
        logger.error(f"✗ MongoDB write failed: {e}")
        logger.warning(
            "Tip: Make sure MongoDB is running locally (mongod) or set "
            "MONGODB_URI to your Atlas cluster URI."
        )
        raise
    finally:
        client.close()


async def export_to_s3(profile: UserProfileDocument, mongodb_uri: str, db_name: str) -> None:
    """Export canonical.json to S3 using ProfileService."""
    from apps.api.services.profile_service import ProfileService
    from motor.motor_asyncio import AsyncIOMotorClient

    client = AsyncIOMotorClient(mongodb_uri)
    db = client[db_name]
    try:
        service = ProfileService(db)
        s3_uri = await service.export_canonical_to_s3(profile.id)
        logger.info(f"✓ Canonical JSON exported to {s3_uri}")
    finally:
        client.close()


async def parse_resume_from_text(text_path: str, user_id: str, args: argparse.Namespace) -> UserProfileDocument:
    """Call Bedrock Claude Haiku to parse a raw text resume file."""
    from apps.api.services.profile_parser import ProfileParserService

    resume_path = Path(text_path)
    if not resume_path.exists():
        raise FileNotFoundError(f"Resume file not found: {resume_path}")
    if not resume_path.suffix.lower() in {".txt", ".md", ""}:
        logger.warning(f"File extension {resume_path.suffix!r} may not be plain text — continuing anyway.")

    raw_text = resume_path.read_text(encoding="utf-8")
    logger.info(f"Loaded resume text: {len(raw_text)} characters from {resume_path}")

    parser = ProfileParserService()
    profile = await parser.parse_resume_text(
        raw_text=raw_text,
        user_id=user_id,
        target_titles=None,  # Will be set manually after review
    )
    logger.info(f"✓ Bedrock parsing complete: {profile.full_name}")
    return profile


# ---------------------------------------------------------------------------
# CLI Entry Point
# ---------------------------------------------------------------------------

def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="CareerAgent — Seed candidate profile to MongoDB",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=__doc__,
    )
    parser.add_argument(
        "--from-text",
        metavar="PATH",
        help="Path to plain-text resume file. Uses Bedrock Claude Haiku to parse it.",
    )
    parser.add_argument(
        "--export-s3",
        action="store_true",
        help="After seeding, export canonical.json to S3.",
    )
    parser.add_argument(
        "--user-id",
        default="default_user",
        help="User ID for the profile document (default: 'default_user').",
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Validate and print profile info but do NOT write to MongoDB.",
    )
    return parser.parse_args()


async def main() -> None:
    args = parse_args()

    mongodb_uri = os.getenv("MONGODB_URI", "mongodb://localhost:27017/career_agent")
    db_name = os.getenv("MONGODB_DB_NAME", "career_agent")

    # -----------------------------------------------------------------------
    # Build / parse profile
    # -----------------------------------------------------------------------
    if args.from_text:
        logger.info(f"Parsing resume from: {args.from_text}")
        profile = await parse_resume_from_text(args.from_text, args.user_id, args)
    else:
        logger.info(f"Using hardcoded demo profile for user_id={args.user_id!r}")
        profile = build_demo_profile(args.user_id)

    # -----------------------------------------------------------------------
    # Seed to MongoDB
    # -----------------------------------------------------------------------
    await seed_profile(profile, mongodb_uri, db_name, dry_run=args.dry_run)

    # -----------------------------------------------------------------------
    # Export canonical.json to S3 (optional)
    # -----------------------------------------------------------------------
    if args.export_s3 and not args.dry_run:
        logger.info("Exporting canonical.json to S3...")
        await export_to_s3(profile, mongodb_uri, db_name)
    elif args.export_s3 and args.dry_run:
        logger.info("[DRY RUN] Skipping S3 export in dry-run mode.")


if __name__ == "__main__":
    asyncio.run(main())
