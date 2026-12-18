"""Gemini client for changelog generation."""

from __future__ import annotations

import logging
import random
import time

from google import genai
from google.genai import types

from app.config import Settings, get_settings
from app.core.exceptions import LLMConfigurationError, LLMError
from app.integrations.llm.output_parser import parse_changelog_output
from app.models.changelog import ChangelogResult
from app.core.observability import timed_metric

logger = logging.getLogger(__name__)


class LLMService:
    """Thin wrapper around the Google Gen AI client."""

    def __init__(
        self,
        settings: Settings | None = None,
        client: genai.Client | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._client = client
        self.last_usage: dict[str, object] = {}

    def _get_client(self) -> genai.Client:
        if self._client is not None:
            return self._client
        if not self._settings.gemini_api_key:
            raise LLMConfigurationError("GEMINI_API_KEY is not configured")
        self._client = genai.Client(
            api_key=self._settings.gemini_api_key,
            http_options=types.HttpOptions(timeout=self._settings.llm_timeout_ms),
        )
        return self._client

    def analyze_changelog(
        self,
        prompt: str,
        evidence_text: str | None = None,
    ) -> ChangelogResult:
        client = self._get_client()
        response = None
        last_error: Exception | None = None
        for attempt in range(self._settings.llm_retry_attempts):
            try:
                logger.info("Sending changelog prompt to Gemini model %s", self._settings.llm_model)
                with timed_metric("gemini_api_latency_ms"):
                    response = client.models.generate_content(
                        model=self._settings.llm_model,
                        contents=prompt,
                        config=types.GenerateContentConfig(
                            temperature=self._settings.llm_temperature,
                            response_mime_type="application/json",
                        ),
                    )
                break
            except LLMConfigurationError:
                raise
            except Exception as exc:
                last_error = exc
                if attempt + 1 < self._settings.llm_retry_attempts:
                    time.sleep(
                        self._settings.retry_backoff_seconds
                        * (2 ** attempt)
                        * (1 + random.random())
                    )
                    continue
        if response is None:
            logger.exception("Gemini API request failed")
            raise LLMError(f"Gemini request failed: {last_error}") from last_error
        
        text = getattr(response, "text", None)
        usage = getattr(response, "usage_metadata", None)
        if usage is not None:
            input_tokens = getattr(usage, "prompt_token_count", None)
            output_tokens = getattr(usage, "candidates_token_count", None)
            total_tokens = getattr(usage, "total_token_count", None)
            if input_tokens is not None or output_tokens is not None:
                input_count = int(input_tokens or 0)
                output_count = int(output_tokens or 0)
                total_count = int(total_tokens or input_count + output_count)
                cost = (
                    input_count * self._settings.llm_input_price_per_million / 1_000_000
                    + output_count * self._settings.llm_output_price_per_million / 1_000_000
                )
                self.last_usage = {
                    "input_tokens": input_count,
                    "output_tokens": output_count,
                    "total_tokens": total_count,
                    "model": self._settings.llm_model,
                    "cost_usd": cost,
                    "usage_source": "provider",
                }
        if not self.last_usage:
            input_count = max(1, (len(prompt) + 3) // 4)
            self.last_usage = {
                "input_tokens": input_count,
                "output_tokens": None,
                "total_tokens": input_count,
                "model": self._settings.llm_model,
                "cost_usd": (
                    input_count
                    * self._settings.llm_input_price_per_million
                    / 1_000_000
                ),
                "usage_source": "estimated",
            }
        logger.info("Received Gemini response; validating JSON schema")
        return parse_changelog_output(text, evidence_text=evidence_text)


def ai_changelog_analyzer(commits: str) -> dict:
    """Compatibility wrapper matching the original function name and return type."""

    result = LLMService().analyze_changelog(commits)
    return result.model_dump()
