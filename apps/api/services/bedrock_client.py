"""
CareerAgent API — Async AWS Bedrock Runtime Client

Wraps the synchronous boto3 Bedrock Runtime client in asyncio-compatible
executor calls so it can be used inside FastAPI async route handlers without
blocking the event loop.

Usage:
    client = BedrockClient()
    text = await client.invoke_claude("Tell me about Python.", max_tokens=512)
    data = await client.invoke_claude_json("Return a JSON with key 'name'.")
"""

import asyncio
import json
import logging
import re
from functools import partial
from typing import Any, Dict, Optional

import boto3
from botocore.exceptions import ClientError

from apps.api.config import get_settings

logger = logging.getLogger(__name__)


class BedrockClient:
    """
    Async wrapper around boto3 bedrock-runtime for Claude model invocations.

    Uses asyncio.get_event_loop().run_in_executor() to avoid blocking the
    FastAPI async event loop with synchronous boto3 calls.
    """

    def __init__(self) -> None:
        settings = get_settings()
        self._region = settings.AWS_REGION
        self._default_model_id = settings.BEDROCK_MODEL_ID
        self._haiku_model_id = settings.BEDROCK_HAIKU_MODEL_ID
        self._client = boto3.client("bedrock-runtime", region_name=self._region)

    # ------------------------------------------------------------------
    # Core invocation
    # ------------------------------------------------------------------

    def _invoke_sync(
        self,
        prompt: str,
        model_id: str,
        max_tokens: int,
        temperature: float,
        system_prompt: Optional[str],
    ) -> str:
        """Synchronous invocation — runs in a thread executor."""
        messages = [{"role": "user", "content": prompt}]

        body: Dict[str, Any] = {
            "anthropic_version": "bedrock-2023-05-31",
            "max_tokens": max_tokens,
            "temperature": temperature,
            "messages": messages,
        }

        if system_prompt:
            body["system"] = system_prompt

        try:
            response = self._client.invoke_model(
                modelId=model_id,
                contentType="application/json",
                accept="application/json",
                body=json.dumps(body),
            )
            response_body = json.loads(response["body"].read())
            return response_body["content"][0]["text"]
        except ClientError as e:
            error_code = e.response["Error"]["Code"]
            logger.error(f"Bedrock ClientError [{error_code}]: {e}")
            raise
        except Exception as e:
            logger.error(f"Bedrock invocation failed: {e}")
            raise

    async def invoke_claude(
        self,
        prompt: str,
        model_id: Optional[str] = None,
        max_tokens: int = 4096,
        temperature: float = 0.1,
        system_prompt: Optional[str] = None,
    ) -> str:
        """
        Invoke Claude and return the raw text response.

        Args:
            prompt: User message content.
            model_id: Override model ID (defaults to BEDROCK_MODEL_ID from settings).
            max_tokens: Maximum tokens in the response.
            temperature: Sampling temperature (lower = more deterministic).
            system_prompt: Optional system-level instruction.

        Returns:
            Raw text string from Claude.
        """
        model = model_id or self._default_model_id
        logger.debug(f"Invoking Bedrock model '{model}' (max_tokens={max_tokens}, temp={temperature})")

        loop = asyncio.get_event_loop()
        fn = partial(
            self._invoke_sync,
            prompt,
            model,
            max_tokens,
            temperature,
            system_prompt,
        )
        return await loop.run_in_executor(None, fn)

    async def invoke_claude_haiku(
        self,
        prompt: str,
        max_tokens: int = 4096,
        temperature: float = 0.1,
        system_prompt: Optional[str] = None,
    ) -> str:
        """Convenience method to invoke Claude Haiku specifically."""
        return await self.invoke_claude(
            prompt=prompt,
            model_id=self._haiku_model_id,
            max_tokens=max_tokens,
            temperature=temperature,
            system_prompt=system_prompt,
        )

    # ------------------------------------------------------------------
    # JSON-mode invocation (with retry on parse error)
    # ------------------------------------------------------------------

    async def invoke_claude_json(
        self,
        prompt: str,
        model_id: Optional[str] = None,
        max_tokens: int = 4096,
        temperature: float = 0.05,
        system_prompt: Optional[str] = None,
        max_retries: int = 3,
    ) -> Dict[str, Any]:
        """
        Invoke Claude and parse the response as JSON.

        Automatically retries up to max_retries times if the response cannot
        be parsed as valid JSON. Extracts JSON from markdown code fences if present.

        Args:
            prompt: User message content.
            model_id: Override model ID.
            max_tokens: Maximum tokens in the response.
            temperature: Very low temperature for structured output.
            system_prompt: Optional system instruction.
            max_retries: Number of retry attempts on JSON parse failure.

        Returns:
            Parsed Python dict.

        Raises:
            ValueError: If JSON cannot be parsed after all retries.
        """
        model = model_id or self._default_model_id

        # Append explicit JSON instruction to the prompt
        json_instruction = "\n\nIMPORTANT: Respond ONLY with a valid JSON object. No markdown, no explanations, no code fences."
        full_prompt = prompt + json_instruction

        for attempt in range(1, max_retries + 1):
            try:
                raw_text = await self.invoke_claude(
                    prompt=full_prompt,
                    model_id=model,
                    max_tokens=max_tokens,
                    temperature=temperature,
                    system_prompt=system_prompt,
                )
                return self._parse_json(raw_text)
            except (json.JSONDecodeError, ValueError) as e:
                logger.warning(f"JSON parse attempt {attempt}/{max_retries} failed: {e}")
                if attempt == max_retries:
                    raise ValueError(
                        f"Failed to parse Claude response as JSON after {max_retries} attempts. "
                        f"Last error: {e}"
                    )
                # Add retry instruction to next prompt
                full_prompt += "\n\nThe previous response was not valid JSON. Try again with ONLY a JSON object."

        # Should not reach here
        raise ValueError("Unexpected retry loop exit.")

    async def invoke_claude_haiku_json(
        self,
        prompt: str,
        max_tokens: int = 4096,
        temperature: float = 0.05,
        system_prompt: Optional[str] = None,
        max_retries: int = 3,
    ) -> Dict[str, Any]:
        """Convenience method to invoke Claude Haiku in JSON mode."""
        return await self.invoke_claude_json(
            prompt=prompt,
            model_id=self._haiku_model_id,
            max_tokens=max_tokens,
            temperature=temperature,
            system_prompt=system_prompt,
            max_retries=max_retries,
        )

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    @staticmethod
    def _parse_json(text: str) -> Dict[str, Any]:
        """
        Attempt to extract and parse JSON from Claude's response.
        Handles markdown code fences (```json ... ```) gracefully.
        """
        text = text.strip()

        # Try direct parse first
        try:
            return json.loads(text)
        except json.JSONDecodeError:
            pass

        # Try extracting from markdown code fence
        fence_match = re.search(r"```(?:json)?\s*(\{.*?\})\s*```", text, re.DOTALL)
        if fence_match:
            try:
                return json.loads(fence_match.group(1))
            except json.JSONDecodeError:
                pass

        # Try finding the outermost JSON object
        brace_match = re.search(r"(\{.*\})", text, re.DOTALL)
        if brace_match:
            try:
                return json.loads(brace_match.group(1))
            except json.JSONDecodeError:
                pass

        raise ValueError(f"Could not extract valid JSON from response. Preview: {text[:200]!r}")


# ---------------------------------------------------------------------------
# Module-level singleton (lazily initialized)
# ---------------------------------------------------------------------------

_bedrock_client: Optional[BedrockClient] = None


def get_bedrock_client() -> BedrockClient:
    """Return the module-level BedrockClient singleton."""
    global _bedrock_client
    if _bedrock_client is None:
        _bedrock_client = BedrockClient()
    return _bedrock_client
