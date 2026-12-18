"""Gemini client for changelog generation."""

from __future__ import annotations

import logging

from google import genai
from google.genai import types

from app.config import Settings, get_settings
from app.core.exceptions import LLMConfigurationError, LLMError
from app.integrations.llm.output_parser import parse_changelog_output
from app.models.changelog import ChangelogResult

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

    def analyze_changelog(self, prompt: str) -> ChangelogResult:
        client = self._get_client()
        try:
            logger.info("Sending changelog prompt to Gemini model %s", self._settings.llm_model)
            response = client.models.generate_content(
                model=self._settings.llm_model,
                contents=prompt,
                config=types.GenerateContentConfig(
                    temperature=self._settings.llm_temperature,
                    response_mime_type="application/json",
                ),
            )
        except LLMConfigurationError:
            raise
        except Exception as exc:
            logger.exception("Gemini API request failed")
            raise LLMError(f"Gemini request failed: {exc}") from exc
        
        text = getattr(response, "text", None)
        logger.info("Received Gemini response; validating JSON schema")
        return parse_changelog_output(text)


def ai_changelog_analyzer(commits: str) -> dict:
    """Compatibility wrapper matching the original function name and return type."""

    result = LLMService().analyze_changelog(commits)
    return result.model_dump()
