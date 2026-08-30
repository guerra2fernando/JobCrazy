"""
CareerAgent — Application Preparation Worker (Phase 5)

Standalone async worker that tailors CV markdown, generates cover letters,
executes dual-stage fact-checking audits, and stores application documents in MongoDB.

Modes:
  1. Direct mode (default): Tailor applications for SCORED jobs with recommendation AUTO_APPLY.
     Optionally pass --job-id to prepare a single specific job application.

  2. SQS mode (--sqs): Long-poll SQS queue for JOB_SCORED_AUTO_APPLY messages
     and prepare applications in real time.

Flags:
  --job-id <id>  Prepare application for a single job by MongoDB ObjectId.
  --dry-run      Tailor and audit application without writing to MongoDB or SQS.
  --sqs          Enable SQS long-poll mode (continuous).
  --verbose      Enable DEBUG logging.

Usage:
    # Direct pass over SCORED jobs in MongoDB
    python -m workers.application.main

    # Prepare single application by job ID
    python -m workers.application.main --job-id 64f1a2b3c4d5e6f7a8b9c0d1

    # Continuous SQS consumer
    python -m workers.application.main --sqs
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
from apps.api.models.job import JobDocument
from apps.api.services.cv_service import CVService
from apps.api.services.sqs_service import get_sqs_service

logger = logging.getLogger("workers.application")


def _setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )


async def run_direct_application_prep(
    job_id: Optional[str] = None,
    dry_run: bool = False,
) -> None:
    """Run direct application tailoring pass over MongoDB jobs."""
    settings = get_settings()

    logger.info("Connecting to MongoDB…")
    client = AsyncIOMotorClient(
        settings.MONGODB_URI,
        serverSelectionTimeoutMS=10000,
        uuidRepresentation="standard",
    )
    db = client[settings.MONGODB_DB_NAME]
    cv_service = CVService(db=db)

    try:
        if job_id:
            if not ObjectId.is_valid(job_id):
                logger.error(f"Invalid job_id: {job_id!r}")
                return

            raw_job = await db["jobs"].find_one({"_id": ObjectId(job_id)})
            if not raw_job:
                logger.error(f"Job {job_id} not found in MongoDB.")
                return

            raw_job["_id"] = str(raw_job["_id"])
            job_doc = JobDocument.model_validate(raw_job)

            logger.info(f"Preparing tailored application for job: {job_doc.id} ({job_doc.company.name} - {job_doc.title.raw})")
            if dry_run:
                logger.info("[DRY-RUN mode — skipping DB/SQS writes]")
            else:
                app_doc = await cv_service.generate_tailored_application(job_doc)
                logger.info(f"Application prep complete: ID={app_doc.id}, status={app_doc.status.value}, retries={app_doc.retry_count}")

        else:
            logger.info("Fetching SCORED jobs pending application preparation…")
            cursor = db["jobs"].find({"status": "SCORED"}).limit(20)
            raw_jobs = await cursor.to_list(length=20)
            logger.info(f"Found {len(raw_jobs)} SCORED jobs for application prep.")

            for r in raw_jobs:
                r["_id"] = str(r["_id"])
                j = JobDocument.model_validate(r)
                if not dry_run:
                    app = await cv_service.generate_tailored_application(j)
                    logger.info(f"Prepared app {app.id} for job {j.id} (status={app.status.value})")
                else:
                    logger.info(f"[DRY-RUN] Evaluated tailoring for job {j.id}")

    finally:
        client.close()


async def run_sqs_application_consumer(dry_run: bool = False) -> None:
    """Continuously long-poll SQS for JOB_SCORED_AUTO_APPLY messages."""
    settings = get_settings()
    sqs = get_sqs_service()
    queue_url = settings.SQS_CV_GENERATION_QUEUE_URL

    if not queue_url:
        logger.warning("SQS_CV_GENERATION_QUEUE_URL not configured. SQS mode requires this setting. Exiting.")
        return

    client = AsyncIOMotorClient(
        settings.MONGODB_URI,
        serverSelectionTimeoutMS=10000,
        uuidRepresentation="standard",
    )
    db = client[settings.MONGODB_DB_NAME]
    cv_service = CVService(db=db)

    logger.info(f"Starting SQS application preparation consumer on queue: {queue_url}")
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
                    logger.debug("No CV generation messages received — long polling…")
                    continue

                for msg in messages:
                    receipt_handle = msg["ReceiptHandle"]
                    try:
                        body = json.loads(msg.get("Body", "{}"))
                        job_id = body.get("job_id")
                        event = body.get("event", "")
                        logger.info(f"Received SQS application task: job_id={job_id}, event={event}")

                        if job_id and ObjectId.is_valid(job_id):
                            raw_job = await db["jobs"].find_one({"_id": ObjectId(job_id)})
                            if raw_job:
                                raw_job["_id"] = str(raw_job["_id"])
                                job_doc = JobDocument.model_validate(raw_job)
                                if not dry_run:
                                    await cv_service.generate_tailored_application(job_doc)
                                else:
                                    logger.info(f"[DRY-RUN] Tailored application for job {job_id}")

                        # Acknowledge message
                        await sqs.delete_message(queue_url, receipt_handle)

                    except Exception as e:
                        logger.error(f"Failed to process CV generation message: {e}")

            except KeyboardInterrupt:
                logger.info("SQS application consumer stopped by user.")
                break
            except Exception as e:
                logger.error(f"SQS consumer error: {e} — retrying in 5s")
                await asyncio.sleep(5)
    finally:
        client.close()


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="CareerAgent Application Preparation Worker — Phase 5",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--job-id", type=str, default="", help="Prepare application for single job by MongoDB ObjectId")
    parser.add_argument("--dry-run", action="store_true", help="Tailor and audit application without writing to MongoDB or SQS")
    parser.add_argument("--sqs", action="store_true", help="Run in SQS long-poll consumer mode (continuous)")
    parser.add_argument("--verbose", action="store_true", help="Enable DEBUG logging")
    return parser.parse_args()


async def main() -> None:
    args = _parse_args()
    _setup_logging(args.verbose)

    logger.info(f"CareerAgent Application Worker | dry_run={args.dry_run} | sqs_mode={args.sqs} | job_id={args.job_id or 'ALL'}")

    if args.sqs:
        await run_sqs_application_consumer(dry_run=args.dry_run)
    else:
        await run_direct_application_prep(job_id=args.job_id, dry_run=args.dry_run)


if __name__ == "__main__":
    asyncio.run(main())
