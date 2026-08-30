"""
CareerAgent — Browser Application Worker (Phase 6)

Standalone async worker that executes Playwright browser application form filling.

Modes:
  1. Direct mode (default): Process PREPARED applications from MongoDB.
     Optionally pass --application-id to process a single application.

  2. SQS mode (--sqs): Long-poll SQS queue for APPLICATION_PREPARED messages
     and execute browser filling in real time.

Flags:
  --application-id <id>  Process a single application by MongoDB ObjectId.
  --job-url <url>        Run browser agent on an arbitrary public job page URL.
  --dry-run              Fill form but stop before clicking final submit button.
  --sqs                  Enable SQS long-poll consumer mode (continuous).
  --verbose              Enable DEBUG logging.

Usage:
    # Process PREPARED applications in MongoDB
    python -m workers.browser.main

    # Test single application in dry-run mode
    python -m workers.browser.main --application-id 64f1a2b3c4d5e6f7a8b9c0d1 --dry-run

    # Continuous SQS consumer
    python -m workers.browser.main --sqs
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys
from typing import Optional

from bson import ObjectId
from motor.motor_asyncio import AsyncIOMotorClient

from apps.api.config import get_settings
from apps.api.models.application import ApplicationDocument
from apps.api.models.job import JobCompany, JobDocument, JobLocation, JobSource, JobStatus, JobTitle
from apps.api.services.scoring import JobScoringService
from apps.api.services.sqs_service import get_sqs_service
from packages.browser.agent import BrowserAgent

logger = logging.getLogger("workers.browser")


def _setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )


async def run_direct_browser_execution(
    application_id: Optional[str] = None,
    job_url: Optional[str] = None,
    dry_run: bool = True,
) -> None:
    """Run direct browser execution pass."""
    settings = get_settings()

    logger.info("Connecting to MongoDB…")
    client = AsyncIOMotorClient(
        settings.MONGODB_URI,
        serverSelectionTimeoutMS=10000,
        uuidRepresentation="standard",
    )
    db = client[settings.MONGODB_DB_NAME]
    agent = BrowserAgent(db=db)
    scoring_svc = JobScoringService(db=db)
    profile = await scoring_svc.get_candidate_profile()

    try:
        if job_url:
            logger.info(f"Running standalone browser agent dry-run for URL: {job_url}")
            mock_job = JobDocument(
                job_hash="d" * 64,
                source=JobSource.DIRECT,
                url=job_url,
                company=JobCompany(name="Target Company", normalized_name="targetcompany"),
                title=JobTitle(raw="Software Engineer", normalized="software engineer"),
                location=JobLocation(raw="Remote", is_remote=True),
                description="Software engineer role.",
                status=JobStatus.PREPARED,
            )
            mock_app = ApplicationDocument(
                job_id="dummy_job_id",
                user_id="default_user",
                status="PREPARED",
            )
            session = await agent.execute_application(mock_app, mock_job, profile, dry_run=True)
            logger.info(f"Job URL Browser Execution finished (state={session.current_state.value}).")

        elif application_id:
            if not ObjectId.is_valid(application_id):
                logger.error(f"Invalid application_id: {application_id!r}")
                return

            raw_app = await db["applications"].find_one({"_id": ObjectId(application_id)})
            if not raw_app:
                logger.error(f"Application {application_id} not found.")
                return

            raw_app["_id"] = str(raw_app["_id"])
            app_doc = ApplicationDocument.model_validate(raw_app)

            raw_job = await db["jobs"].find_one({"_id": ObjectId(app_doc.job_id)})
            if not raw_job:
                logger.error(f"Job {app_doc.job_id} not found.")
                return

            raw_job["_id"] = str(raw_job["_id"])
            job_doc = JobDocument.model_validate(raw_job)

            session = await agent.execute_application(app_doc, job_doc, profile, dry_run=dry_run)
            logger.info(f"Application execution finished: state={session.current_state.value}")

        else:
            logger.info("Fetching PREPARED applications from MongoDB…")
            cursor = db["applications"].find({"status": "PREPARED"}).limit(10)
            raw_apps = await cursor.to_list(length=10)
            logger.info(f"Found {len(raw_apps)} PREPARED applications for browser execution.")

            for r in raw_apps:
                r["_id"] = str(r["_id"])
                a = ApplicationDocument.model_validate(r)
                raw_j = await db["jobs"].find_one({"_id": ObjectId(a.job_id)})
                if raw_j:
                    raw_j["_id"] = str(raw_j["_id"])
                    j = JobDocument.model_validate(raw_j)
                    sess = await agent.execute_application(a, j, profile, dry_run=dry_run)
                    logger.info(f"Executed app {a.id} (final state={sess.current_state.value})")

    finally:
        client.close()


async def run_sqs_browser_consumer(dry_run: bool = True) -> None:
    """Continuously long-poll SQS for APPLICATION_PREPARED messages."""
    settings = get_settings()
    sqs = get_sqs_service()
    queue_url = settings.SQS_BROWSER_APP_QUEUE_URL

    if not queue_url:
        logger.warning("SQS_BROWSER_APP_QUEUE_URL not configured. SQS mode requires this setting. Exiting.")
        return

    client = AsyncIOMotorClient(
        settings.MONGODB_URI,
        serverSelectionTimeoutMS=10000,
        uuidRepresentation="standard",
    )
    db = client[settings.MONGODB_DB_NAME]
    agent = BrowserAgent(db=db)
    scoring_svc = JobScoringService(db=db)
    profile = await scoring_svc.get_candidate_profile()

    logger.info(f"Starting SQS browser consumer on queue: {queue_url}")
    logger.info("Press Ctrl+C to stop.")

    try:
        while True:
            try:
                messages = await sqs.receive_messages(
                    queue_url=queue_url,
                    max_messages=1,
                    wait_time=20,
                )

                if not messages:
                    logger.debug("No browser messages received — long polling…")
                    continue

                for msg in messages:
                    receipt_handle = msg["ReceiptHandle"]
                    try:
                        body = json.loads(msg.get("Body", "{}"))
                        app_id = body.get("application_id")
                        job_id = body.get("job_id")
                        event = body.get("event", "")
                        logger.info(f"Received SQS browser task: app_id={app_id}, job_id={job_id}, event={event}")

                        if app_id and ObjectId.is_valid(app_id) and job_id and ObjectId.is_valid(job_id):
                            raw_app = await db["applications"].find_one({"_id": ObjectId(app_id)})
                            raw_job = await db["jobs"].find_one({"_id": ObjectId(job_id)})

                            if raw_app and raw_job:
                                raw_app["_id"] = str(raw_app["_id"])
                                raw_job["_id"] = str(raw_job["_id"])
                                app_doc = ApplicationDocument.model_validate(raw_app)
                                job_doc = JobDocument.model_validate(raw_job)

                                await agent.execute_application(app_doc, job_doc, profile, dry_run=dry_run)

                        # Acknowledge message
                        await sqs.delete_message(queue_url, receipt_handle)

                    except Exception as e:
                        logger.error(f"Failed to process browser message: {e}")

            except KeyboardInterrupt:
                logger.info("SQS browser consumer stopped by user.")
                break
            except Exception as e:
                logger.error(f"SQS consumer error: {e} — retrying in 5s")
                await asyncio.sleep(5)
    finally:
        client.close()


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="CareerAgent Browser Worker — Phase 6",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--application-id", type=str, default="", help="Process single application by MongoDB ObjectId")
    parser.add_argument("--job-url", type=str, default="", help="Run browser agent on arbitrary job URL")
    parser.add_argument("--dry-run", action="store_true", default=True, help="Fill form but stop before final submit button click")
    parser.add_argument("--sqs", action="store_true", help="Run in SQS long-poll consumer mode (continuous)")
    parser.add_argument("--verbose", action="store_true", help="Enable DEBUG logging")
    return parser.parse_args()


async def main() -> None:
    args = _parse_args()
    _setup_logging(args.verbose)

    logger.info(f"CareerAgent Browser Worker | dry_run={args.dry_run} | sqs_mode={args.sqs}")

    if args.sqs:
        await run_sqs_browser_consumer(dry_run=args.dry_run)
    else:
        await run_direct_browser_execution(
            application_id=args.application_id,
            job_url=args.job_url,
            dry_run=args.dry_run,
        )


if __name__ == "__main__":
    asyncio.run(main())
