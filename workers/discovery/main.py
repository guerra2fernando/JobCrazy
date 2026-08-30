"""
CareerAgent — Discovery Worker (Phase 3)

Standalone async worker that triggers job discovery runs.

Modes:
  1. Direct mode (default): Run a single discovery pass and exit.
     Perfect for EventBridge-triggered Lambda or cron invocations.

  2. SQS mode (--sqs): Long-poll SQS for DISCOVERY_TRIGGER messages
     and run a discovery pass for each message received.

Flags:
  --dry-run   Fetch and normalize jobs without writing to MongoDB or SQS.
  --sqs       Enable SQS long-poll mode (continuous).
  --verbose   Enable DEBUG logging.

Usage:
    # Single direct pass (default configs from settings)
    python -m workers.discovery.main

    # Dry-run to inspect normalized output
    python -m workers.discovery.main --dry-run --verbose

    # Continuous SQS consumer
    python -m workers.discovery.main --sqs

    # Direct pass with inline config override (JSON)
    python -m workers.discovery.main --configs '[{"source":"greenhouse","board_token":"stripe"}]'
"""

from __future__ import annotations

import argparse
import asyncio
import json
import logging
import sys

from motor.motor_asyncio import AsyncIOMotorClient

from apps.api.config import get_settings
from apps.api.services.discovery import JobDiscoveryService
from apps.api.services.sqs_service import SQSService, get_sqs_service

logger = logging.getLogger("workers.discovery")


# ---------------------------------------------------------------------------
# Bootstrap helpers
# ---------------------------------------------------------------------------

def _setup_logging(verbose: bool = False) -> None:
    level = logging.DEBUG if verbose else logging.INFO
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s — %(message)s",
        datefmt="%Y-%m-%dT%H:%M:%S",
    )


def _get_discovery_configs(settings, override: str = "") -> list:
    """
    Resolve discovery configs from (in order of priority):
      1. --configs CLI argument (JSON string)
      2. DISCOVERY_CONFIGS setting (JSON string)
      3. Hardcoded demo configs (dev fallback)
    """
    if override:
        try:
            return json.loads(override)
        except json.JSONDecodeError as e:
            logger.error(f"Invalid --configs JSON: {e}")
            sys.exit(1)

    configs_json = getattr(settings, "DISCOVERY_CONFIGS", "[]")
    try:
        configs = json.loads(configs_json)
        if configs:
            return configs
    except json.JSONDecodeError:
        logger.warning("DISCOVERY_CONFIGS is not valid JSON — falling back to demo configs")

    # Developer fallback: a handful of well-known public Greenhouse boards
    logger.info("Using demo discovery configs (dev fallback)")
    return [
        {"source": "greenhouse", "board_token": "gitlab"},
        {"source": "greenhouse", "board_token": "hubspot"},
        {"source": "lever",      "company_id":  "auth0"},
    ]


# ---------------------------------------------------------------------------
# Core runner
# ---------------------------------------------------------------------------

async def run_discovery(
    configs: list,
    dry_run: bool = False,
    enqueue: bool = True,
) -> None:
    """
    Execute a single discovery pass.

    Args:
        configs:  List of discovery config dicts
        dry_run:  If True, skip all MongoDB writes and SQS enqueuing
        enqueue:  If True (and not dry_run), enqueue new jobs to scoring queue
    """
    settings = get_settings()

    # Connect to MongoDB
    logger.info("Connecting to MongoDB…")
    client = AsyncIOMotorClient(
        settings.MONGODB_URI,
        serverSelectionTimeoutMS=10000,
        uuidRepresentation="standard",
    )
    db = client[settings.MONGODB_DB_NAME]

    # Optional SQS service
    sqs = get_sqs_service() if enqueue and not dry_run else None

    try:
        service = JobDiscoveryService()
        logger.info(
            f"Starting discovery: {len(configs)} source(s) configured, "
            f"dry_run={dry_run}"
        )
        result = await service.discover_and_store(
            db=db,
            configs=configs,
            sqs_service=sqs,
            dry_run=dry_run,
        )

        # Summary report
        logger.info("=" * 60)
        logger.info("DISCOVERY PASS COMPLETE")
        logger.info(f"  Total fetched    : {result.total_fetched}")
        logger.info(f"  New jobs stored  : {result.new_jobs}")
        logger.info(f"  Duplicates skipped: {result.duplicates_skipped}")
        logger.info(f"  Errors           : {result.errors}")
        if result.new_job_ids and not dry_run:
            logger.info(f"  New job IDs      : {result.new_job_ids[:5]}{'…' if len(result.new_job_ids) > 5 else ''}")
        if result.error_details:
            for err in result.error_details:
                logger.warning(f"  Error: {err}")
        logger.info("=" * 60)

    finally:
        client.close()


# ---------------------------------------------------------------------------
# SQS consumer loop
# ---------------------------------------------------------------------------

async def run_sqs_consumer(configs: list, dry_run: bool = False) -> None:
    """
    Continuously long-poll SQS for discovery trigger messages.

    On each DISCOVERY_TRIGGER message:
      - Parse optional config override from message body
      - Run a discovery pass
      - Delete the message from the queue

    Runs until KeyboardInterrupt.
    """
    settings = get_settings()
    sqs = get_sqs_service()
    discovery_queue_url = getattr(settings, "SQS_JOB_DISCOVERY_QUEUE_URL", "")

    if not discovery_queue_url:
        logger.warning(
            "SQS_JOB_DISCOVERY_QUEUE_URL not configured. "
            "SQS mode requires this setting. Exiting."
        )
        return

    logger.info(f"Starting SQS long-poll consumer on queue: {discovery_queue_url}")
    logger.info("Press Ctrl+C to stop.")

    while True:
        try:
            messages = await sqs.receive_messages(
                queue_url=discovery_queue_url,
                max_messages=1,
                wait_time=20,
            )

            if not messages:
                logger.debug("No messages received — long polling…")
                continue

            for msg in messages:
                receipt_handle = msg["ReceiptHandle"]
                try:
                    body = json.loads(msg.get("Body", "{}"))
                    event = body.get("event", "")
                    logger.info(f"Received SQS message: event={event}")

                    if event == "DISCOVERY_TRIGGER":
                        # Allow per-message config override
                        msg_configs = body.get("config", {}).get("sources", configs)
                        await run_discovery(msg_configs, dry_run=dry_run, enqueue=True)
                    else:
                        logger.warning(f"Unknown event type '{event}' — skipping")

                    # Acknowledge message
                    await sqs.delete_message(discovery_queue_url, receipt_handle)

                except Exception as e:
                    logger.error(f"Failed to process SQS message: {e}")
                    # Do not delete — let the message become visible again for retry

        except KeyboardInterrupt:
            logger.info("SQS consumer stopped by user.")
            break
        except Exception as e:
            logger.error(f"SQS consumer error: {e} — retrying in 5s")
            await asyncio.sleep(5)


# ---------------------------------------------------------------------------
# CLI entry point
# ---------------------------------------------------------------------------

def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="CareerAgent Discovery Worker — Phase 3",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Fetch and normalize jobs without writing to MongoDB or SQS",
    )
    parser.add_argument(
        "--sqs",
        action="store_true",
        help="Run in SQS long-poll consumer mode (continuous)",
    )
    parser.add_argument(
        "--configs",
        type=str,
        default="",
        help='JSON array of discovery configs, e.g. \'[{"source":"greenhouse","board_token":"stripe"}]\'',
    )
    parser.add_argument(
        "--verbose",
        action="store_true",
        help="Enable DEBUG logging",
    )
    return parser.parse_args()


async def main() -> None:
    args = _parse_args()
    _setup_logging(args.verbose)

    settings = get_settings()
    configs = _get_discovery_configs(settings, override=args.configs)

    logger.info(f"CareerAgent Discovery Worker | dry_run={args.dry_run} | sqs_mode={args.sqs}")
    logger.info(f"Discovery configs: {json.dumps(configs, indent=2)}")

    if args.sqs:
        await run_sqs_consumer(configs=configs, dry_run=args.dry_run)
    else:
        await run_discovery(configs=configs, dry_run=args.dry_run, enqueue=True)


if __name__ == "__main__":
    asyncio.run(main())
