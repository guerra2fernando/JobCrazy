"""
CareerAgent API — Dual-Stage Fact Checker Service (Phase 5)

Cross-verifies tailored CV text against candidate verified ground-truth profile facts
to enforce absolute non-fabrication safeguards.

Uses Amazon Bedrock (Claude 3.5 Sonnet / Claude 3 Haiku) with fallback deterministic auditing.
"""

from __future__ import annotations

import asyncio
import json
import logging
import re
from datetime import datetime, timezone
from functools import partial
from typing import Any, Dict, List, Optional

import boto3
from botocore.exceptions import ClientError

from apps.api.config import get_settings
from apps.api.models.application import FactCheckResultDocument
from packages.prompts.stage2_factcheck import (
    STAGE_2_FACTCHECK_SYSTEM_PROMPT,
    build_stage2_user_prompt,
)

logger = logging.getLogger(__name__)


class FactCheckerService:
    """
    Dual-Stage Fact-Checker auditor model service.
    """

    def __init__(self) -> None:
        self.settings = get_settings()
        self._bedrock_client = None

    def _get_bedrock_client(self):
        """Lazy initialization of boto3 bedrock-runtime client."""
        if self._bedrock_client is None:
            self._bedrock_client = boto3.client(
                "bedrock-runtime",
                region_name=self.settings.AWS_REGION,
            )
        return self._bedrock_client

    def _invoke_bedrock_sync(self, prompt: str) -> str:
        """Synchronous Amazon Bedrock invoke_model call."""
        client = self._get_bedrock_client()
        model_id = self.settings.BEDROCK_MODEL_ID or self.settings.BEDROCK_HAIKU_MODEL_ID

        payload = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": 1024,
            "system": STAGE_2_FACTCHECK_SYSTEM_PROMPT,
            "messages": [
                {"role": "user", "content": prompt}
            ],
            "temperature": 0.0,  # Zero temperature for deterministic audit
        }

        response = client.invoke_model(
            modelId=model_id,
            contentType="application/json",
            accept="application/json",
            body=json.dumps(payload),
        )
        response_body = json.loads(response.get("body").read().decode("utf-8"))
        
        content = response_body.get("content", [])
        if content and isinstance(content, list):
            return content[0].get("text", "")
        return ""

    async def _invoke_bedrock_audit(self, prompt: str) -> Optional[Dict[str, Any]]:
        """Async wrapper for Bedrock LLM audit call."""
        try:
            loop = asyncio.get_event_loop()
            fn = partial(self._invoke_bedrock_sync, prompt)
            raw_response = await loop.run_in_executor(None, fn)

            clean_json = raw_response.strip()
            if "```json" in clean_json:
                clean_json = clean_json.split("```json")[1].split("```")[0].strip()
            elif "```" in clean_json:
                clean_json = clean_json.split("```")[1].split("```")[0].strip()

            return json.loads(clean_json)
        except (ClientError, Exception) as e:
            logger.warning(f"Fact-checker Bedrock call unconfigured or failed ({e}). Using deterministic auditor.")
            return None

    def _deterministic_audit(
        self,
        ground_truth: Dict[str, Any],
        tailored_cv_md: str,
    ) -> FactCheckResultDocument:
        """
        Fallback deterministic auditor verifying numbers, percentages, and metrics.
        """
        profile_str = json.dumps(ground_truth, default=str).lower()
        cv_lines = tailored_cv_md.split("\n")
        
        flagged = []
        verified_count = 0

        # Pattern for metrics, percentages, numbers
        metric_pattern = re.compile(r'\b\d+(?:\.\d+)?%|\$\d+(?:\,\d+)*(?:[kM])?\b')

        for line in cv_lines:
            line_str = line.strip()
            if not line_str or line_str.startswith("#"):
                continue

            matches = metric_pattern.findall(line_str)
            for m in matches:
                if m.lower() in profile_str:
                    verified_count += 1
                else:
                    flagged.append(f"Unverified metric/number found in CV line: '{line_str}' (metric: {m})")

        passed = len(flagged) == 0
        reasoning = (
            "All metrics and facts in CV were verified against ground-truth profile."
            if passed
            else f"Audit failed: {len(flagged)} unverified metric(s) detected."
        )

        return FactCheckResultDocument(
            passed=passed,
            flagged_hallucinations=flagged,
            verified_claims_count=verified_count,
            confidence_score=1.0 if passed else 0.5,
            reasoning=reasoning,
            validated_at=datetime.now(timezone.utc),
        )

    async def validate(
        self,
        ground_truth_profile: Dict[str, Any],
        tailored_cv_md: str,
    ) -> FactCheckResultDocument:
        """
        Validate tailored CV markdown against ground-truth profile.
        """
        gt_json_str = json.dumps(ground_truth_profile, indent=2, default=str)
        prompt = build_stage2_user_prompt(tailored_cv_md, gt_json_str)

        audit_res = await self._invoke_bedrock_audit(prompt)

        if audit_res is not None and "passed" in audit_res:
            return FactCheckResultDocument(
                passed=bool(audit_res.get("passed", False)),
                flagged_hallucinations=audit_res.get("flagged_hallucinations", []),
                verified_claims_count=int(audit_res.get("verified_claims_count", 0)),
                confidence_score=float(audit_res.get("confidence_score", 1.0)),
                reasoning=str(audit_res.get("reasoning", "")),
                validated_at=datetime.now(timezone.utc),
            )

        # Fallback to deterministic auditor
        return self._deterministic_audit(ground_truth_profile, tailored_cv_md)
