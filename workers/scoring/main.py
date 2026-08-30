"""
CareerAgent — AI Job Scoring Worker (Phase 4)

Standalone async worker that evaluates candidate fit for discovered job postings.

Modes:
  1. Direct mode (default): Batch score pending DISCOVERED jobs from MongoDB and exit.
     Optionally pass --job-id to score a single specific job.

  2. SQS mode (--sqs): Long-poll SQS queue for JOB_DISCOVERED messages
     and score each incoming job posting in real time.

Flags:
  --job-id <id>  Score a single job by MongoDB ObjectId.
  --limit <N>    Maximum number of pending DISCOVERED jobs to score (default: 50).
  --dry-run      Evaluate scores without writing to MongoDB or SQS.
  --sqs          Enable SQS long-poll mode (continuous).
  --verbose      Enable DEBUG logging.

Usage:
    # Direct pass over all DISCOVERED jobs in MongoDB
    python -m workers.scoring.main

    # Score a single specific job
    python -m workers.scoring.main --job-id 64f1a2b3c4d5e6f7a8b9c0d1

    # Continuous SQS consumer
    python -m workers.scoring.main --sqs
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
from apps.api.services.scoring import JobScoringService
from apps.api.services.sqs_service import get_sqs_service

logger = logging.getLogger("workers.scoring")


def _setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )


async def run_direct_scoring(
    job_id: Optional[str] = None,
    limit: int = 50,
    dry_run: bool = False,
) -> None:
    """Run direct scoring pass over MongoDB jobs."""
    settings = get_settings()

    logger.info("Connecting to MongoDB…")
    client = AsyncIOMotorClient(
        settings.MONGODB_URI,
        serverSelectionTimeoutMS=10000,
        uuidRepresentation="standard",
    )
    db = client[settings.MONGODB_DB_NAME]
    service = JobScoringService(db=db)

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

            logger.info(f"Scoring single job: {job_doc.id} ({job_doc.company.name} - {job_doc.title.raw})")
            if dry_run:
                profile = await service.get_candidate_profile()
                eval_res = service._evaluate_heuristic(job_doc, profile)
                logger.info(f"[DRY-RUN] Score: {eval_res['overall_score']}, Recommendation: {eval_res['recommendation']}")
            else:
                score_doc = await service.score_job(job_doc)
                logger.info(f"Score complete: Score={score_doc.overall_score}, Recommendation={score_doc.recommendation.value}")

        else:
            logger.info(f"Batch scoring up to {limit} DISCOVERED jobs…")
            if dry_run:
                logger.info("[DRY-RUN mode enabled — skipping DB writes]")
                cursor = db["jobs"].find({"status": "DISCOVERED"}).limit(limit)
                raw_jobs = await cursor.to_list(length=limit)
                profile = await service.get_candidate_profile()
                for r in raw_jobs:
                    r["_id"] = str(r["_id"])
                    j = JobDocument.model_validate(r)
                    res = service._evaluate_heuristic(j, profile)
                    logger.info(f"[DRY-RUN] Job {j.id} ({j.title.raw}): score={res['overall_score']}, rec={res['recommendation']}")
            else:
                batch_res = await service.score_pending_jobs(limit=limit)
                logger.info("=" * 60)
                logger.info("BATCH SCORING COMPLETE")
                logger.info(f"  Total pending jobs : {batch_res.total_jobs}")
                logger.info(f"  Scored             : {batch_res.scored_count}")
                logger.info(f"  AUTO_APPLY (>=85)  : {batch_res.auto_apply_count}")
                logger.info(f"  REVIEW (70-84)     : {batch_res.review_count}")
                logger.info(f"  SKIPPED (<70)      : {batch_res.skipped_count}")
                logger.info(f"  Errors             : {batch_res.errors_count}")
                logger.info("=" * 60)

    finally:
        client.close()


async def run_sqs_scoring_consumer(dry_run: bool = False) -> None:
    """Continuously long-poll SQS for JOB_DISCOVERED messages."""
    settings = get_settings()
    sqs = get_sqs_service()
    queue_url = settings.SQS_JOB_SCORING_QUEUE_URL

    if not queue_url:
        logger.warning("SQS_JOB_SCORING_QUEUE_URL not configured. SQS mode requires this setting. Exiting.")
        return

    client = AsyncIOMotorClient(
        settings.MONGODB_URI,
        serverSelectionTimeoutMS=10000,
        uuidRepresentation="standard",
    )
    db = client[settings.MONGODB_DB_NAME]
    service = JobScoringService(db=db)

    logger.info(f"Starting SQS scoring consumer on queue: {queue_url}")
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
                    logger.debug("No scoring messages received — long polling…")
                    continue

                for msg in messages:
                    receipt_handle = msg["ReceiptHandle"]
                    try:
                        body = json.loads(msg.get("Body", "{}"))
                        job_id = body.get("job_id")
                        event = body.get("event", "")
                        logger.info(f"Received SQS scoring task: job_id={job_id}, event={event}")

                        if job_id and ObjectId.is_valid(job_id):
                            raw_job = await db["jobs"].find_one({"_id": ObjectId(job_id)})
                            if raw_job:
                                raw_job["_id"] = str(raw_job["_id"])
                                job_doc = JobDocument.model_validate(raw_job)
                                if not dry_run:
                                    await service.score_job(job_doc)
                                else:
                                    logger.info(f"[DRY-RUN] Evaluated job {job_id}")

                        # Acknowledge message
                        await sqs.delete_message(queue_url, receipt_handle)

                    except Exception as e:
                        logger.error(f"Failed to process scoring message: {e}")

            except KeyboardInterrupt:
                logger.info("SQS scoring consumer stopped by user.")
                break
            except Exception as e:
                logger.error(f"SQS consumer error: {e} — retrying in 5s")
                await asyncio.sleep(5)
    finally:
        client.close()


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="CareerAgent AI Job Scoring Worker — Phase 4",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--job-id", type=str, default="", help="Score single job by MongoDB ObjectId")
    parser.add_argument("--limit", type=int, default=50, help="Maximum number of DISCOVERED jobs to score in batch")
    parser.add_argument("--dry-run", action="store_true", help="Evaluate scores without writing to MongoDB or SQS")
    parser.add_argument("--sqs", action="store_true", help="Run in SQS long-poll consumer mode (continuous)")
    parser.add_argument("--verbose", action="store_true", help="Enable DEBUG logging")
    return parser.parse_args()


async def main() -> None:
    args = _parse_args()
    _setup_logging(args.verbose)

    logger.info(f"CareerAgent Scoring Worker | dry_run={args.dry_run} | sqs_mode={args.sqs} | job_id={args.job_id or 'ALL'}")

    if args.sqs:
        await run_sqs_scoring_consumer(dry_run=args.dry_run)
    else:
        await run_direct_scoring(job_id=args.job_id, limit=args.limit, dry_run=args.dry_run)


if __name__ == "__main__":
    asyncio.run(main())
