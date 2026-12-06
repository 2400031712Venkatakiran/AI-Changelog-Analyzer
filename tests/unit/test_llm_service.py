"""Gemini wrapper tests with a fake client."""

from types import SimpleNamespace
from unittest.mock import MagicMock

import pytest

from app.core.exceptions import ChangelogParseError, LLMConfigurationError, LLMError
from app.integrations.llm.llm_service import LLMService


def test_analyze_changelog_parses_json(settings):
    client = MagicMock()
    client.models.generate_content.return_value = SimpleNamespace(
        text='{"summary":"s","overall_summary":"o","features":[],"bug_fixes":[],"improvements":[],"breaking_changes":[]}'
    )
    service = LLMService(settings=settings, client=client)

    result = service.analyze_changelog("prompt")

    assert result.summary == "s"
    kwargs = client.models.generate_content.call_args.kwargs
    assert kwargs["model"] == "gemini-2.5-flash"
    assert kwargs["config"].response_mime_type == "application/json"


def test_missing_api_key_raises_configuration_error(monkeypatch):
    monkeypatch.delenv("GEMINI_API_KEY", raising=False)
    from app.config import Settings

    settings = Settings(GEMINI_API_KEY=None, GITHUB_TOKEN="t")
    service = LLMService(settings=settings)

    with pytest.raises(LLMConfigurationError):
        service.analyze_changelog("prompt")


def test_invalid_model_json_raises_parse_error(settings):
    client = MagicMock()
    client.models.generate_content.return_value = SimpleNamespace(text="nope")
    service = LLMService(settings=settings, client=client)

    with pytest.raises(ChangelogParseError):
        service.analyze_changelog("prompt")


def test_client_exception_becomes_llm_error(settings):
    client = MagicMock()
    client.models.generate_content.side_effect = RuntimeError("network")
    service = LLMService(settings=settings, client=client)

    with pytest.raises(LLMError):
        service.analyze_changelog("prompt")
