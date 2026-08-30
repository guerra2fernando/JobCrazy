"""
CareerAgent API — SQS Service (Phase 3)

Thin async wrapper around the boto3 SQS client.
Uses asyncio.get_event_loop().run_in_executor() to prevent blocking
the FastAPI event loop — same pattern as BedrockClient.

Graceful no-op behavior when queue URLs are empty (dev/test mode).
"""

from __future__ import annotations

import asyncio
import json
import logging
from datetime import datetime, timezone
from functools import partial
from typing import Any, Dict, Optional

import boto3
from botocore.exceptions import ClientError

from apps.api.config import get_settings

logger = logging.getLogger(__name__)


class SQSService:
    """
    Async wrapper around boto3 SQS for CareerAgent queue operations.

    Supports:
      - Enqueuing new jobs for AI scoring
      - Enqueuing discovery trigger messages
      - Long-polling SQS messages (for worker processes)
    """

    def __init__(self) -> None:
        settings = get_settings()
        self._region = settings.AWS_REGION
        self._scoring_queue_url = settings.SQS_JOB_SCORING_QUEUE_URL
        self._discovery_queue_url = getattr(settings, "SQS_JOB_DISCOVERY_QUEUE_URL", "")
        self._cv_gen_queue_url = settings.SQS_CV_GENERATION_QUEUE_URL
        self._browser_app_queue_url = settings.SQS_BROWSER_APP_QUEUE_URL
        self._review_queue_url = settings.SQS_REVIEW_QUEUE_URL
        self._client = boto3.client("sqs", region_name=self._region)

    # ------------------------------------------------------------------
    # Send helpers
    # ------------------------------------------------------------------

    def _send_message_sync(self, queue_url: str, message_body: Dict[str, Any]) -> str:
        """Synchronous SQS SendMessage — runs in thread executor."""
        try:
            response = self._client.send_message(
                QueueUrl=queue_url,
                MessageBody=json.dumps(message_body),
            )
            return response.get("MessageId", "")
        except ClientError as e:
            error_code = e.response["Error"]["Code"]
            logger.error(f"SQS ClientError [{error_code}] sending to {queue_url}: {e}")
            raise
        except Exception as e:
            logger.error(f"SQS send failed: {e}")
            raise

    async def _send_message(self, queue_url: str, message_body: Dict[str, Any]) -> str:
        """
        Async SQS SendMessage.

        Returns empty string (no-op) if queue_url is not configured.
        """
        if not queue_url:
            logger.debug("SQS queue URL not configured — message not sent (dev mode)")
            return ""

        loop = asyncio.get_event_loop()
        fn = partial(self._send_message_sync, queue_url, message_body)
        return await loop.run_in_executor(None, fn)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    async def enqueue_job_for_scoring(self, job_id: str) -> str:
        """
        Enqueue a newly discovered job to the AI scoring queue.

        Message schema:
            {
                "job_id": "<mongodb_object_id>",
                "event": "JOB_DISCOVERED",
                "enqueued_at": "<iso8601>"
            }

        Args:
            job_id: MongoDB ObjectId string of the inserted job document

        Returns:
            SQS MessageId (empty string in dev mode)
        """
        message = {
            "job_id": job_id,
            "event": "JOB_DISCOVERED",
            "enqueued_at": datetime.now(timezone.utc).isoformat(),
        }
        message_id = await self._send_message(self._scoring_queue_url, message)
        if message_id:
            logger.info(f"Enqueued job {job_id} to scoring queue. MessageId={message_id}")
        return message_id

    async def enqueue_discovery_run(self, config: Optional[Dict] = None) -> str:
        """
        Enqueue a discovery trigger message to the discovery queue.

        Message schema:
            {
                "event": "DISCOVERY_TRIGGER",
                "config": {...},
                "enqueued_at": "<iso8601>"
            }

        Args:
            config: Optional override discovery config dict

        Returns:
            SQS MessageId (empty string in dev mode)
        """
        message = {
            "event": "DISCOVERY_TRIGGER",
            "config": config or {},
            "enqueued_at": datetime.now(timezone.utc).isoformat(),
        }
        message_id = await self._send_message(self._discovery_queue_url, message)
        if message_id:
            logger.info(f"Enqueued discovery trigger. MessageId={message_id}")
        return message_id

    async def enqueue_job_for_cv_generation(self, job_id: str, score_id: str) -> str:
        """
        Enqueue a high-scoring job (AUTO_APPLY) to the CV generation queue.

        Message schema:
            {
                "job_id": "<mongodb_object_id>",
                "score_id": "<mongodb_object_id>",
                "event": "JOB_SCORED_AUTO_APPLY",
                "enqueued_at": "<iso8601>"
            }
        """
        message = {
            "job_id": job_id,
            "score_id": score_id,
            "event": "JOB_SCORED_AUTO_APPLY",
            "enqueued_at": datetime.now(timezone.utc).isoformat(),
        }
        message_id = await self._send_message(self._cv_gen_queue_url, message)
        if message_id:
            logger.info(f"Enqueued job {job_id} to CV generation queue. MessageId={message_id}")
        return message_id

    async def enqueue_application_for_browser(self, application_id: str, job_id: str) -> str:
        """
        Enqueue a prepared application to the browser application queue for auto-filling.

        Message schema:
            {
                "application_id": "<mongodb_object_id>",
                "job_id": "<mongodb_object_id>",
                "event": "APPLICATION_PREPARED",
                "enqueued_at": "<iso8601>"
            }
        """
        message = {
            "application_id": application_id,
            "job_id": job_id,
            "event": "APPLICATION_PREPARED",
            "enqueued_at": datetime.now(timezone.utc).isoformat(),
        }
        message_id = await self._send_message(self._browser_app_queue_url, message)
        if message_id:
            logger.info(f"Enqueued application {application_id} to browser app queue. MessageId={message_id}")
        return message_id



    # ------------------------------------------------------------------
    # Receive helper (for worker processes)
    # ------------------------------------------------------------------

    def _receive_messages_sync(
        self, queue_url: str, max_messages: int = 1, wait_time: int = 20
    ) -> list:
        """Synchronous SQS ReceiveMessage — runs in thread executor."""
        try:
            response = self._client.receive_message(
                QueueUrl=queue_url,
                MaxNumberOfMessages=max_messages,
                WaitTimeSeconds=wait_time,  # Long polling
                AttributeNames=["All"],
            )
            return response.get("Messages", [])
        except ClientError as e:
            error_code = e.response["Error"]["Code"]
            logger.error(f"SQS ReceiveMessage error [{error_code}]: {e}")
            return []

    async def receive_messages(
        self, queue_url: str, max_messages: int = 1, wait_time: int = 20
    ) -> list:
        """
        Async long-poll receive from an SQS queue.

        Args:
            queue_url:    The SQS queue URL to poll
            max_messages: Maximum number of messages to receive (1-10)
            wait_time:    Long-poll wait time in seconds (up to 20)

        Returns:
            List of SQS message dicts
        """
        if not queue_url:
            return []
        loop = asyncio.get_event_loop()
        fn = partial(self._receive_messages_sync, queue_url, max_messages, wait_time)
        return await loop.run_in_executor(None, fn)

    def _delete_message_sync(self, queue_url: str, receipt_handle: str) -> None:
        """Synchronous SQS DeleteMessage."""
        try:
            self._client.delete_message(
                QueueUrl=queue_url,
                ReceiptHandle=receipt_handle,
            )
        except ClientError as e:
            logger.error(f"SQS DeleteMessage error: {e}")
            raise

    async def delete_message(self, queue_url: str, receipt_handle: str) -> None:
        """
        Async delete a processed SQS message (acknowledges processing).

        Args:
            queue_url:       The SQS queue URL
            receipt_handle:  The message's ReceiptHandle from receive_messages
        """
        loop = asyncio.get_event_loop()
        fn = partial(self._delete_message_sync, queue_url, receipt_handle)
        await loop.run_in_executor(None, fn)


# ---------------------------------------------------------------------------
# Module-level singleton
# ---------------------------------------------------------------------------

_sqs_service: Optional[SQSService] = None


def get_sqs_service() -> SQSService:
    """Return the module-level SQSService singleton."""
    global _sqs_service
    if _sqs_service is None:
        _sqs_service = SQSService()
    return _sqs_service
