"""Changelog JSON extraction and schema validation."""

import pytest

from app.core.exceptions import ChangelogParseError
from app.integrations.llm.output_parser import parse_changelog_output

VALID = {
    "summary": "Auth updates",
    "overall_summary": "Login and session handling changed.",
    "features": ["login"],
    "bug_fixes": [],
    "improvements": ["refactor"],
    "breaking_changes": [],
}


def test_parse_plain_json():
    import json

    result = parse_changelog_output(json.dumps(VALID))
    assert result.summary == "Auth updates"
    assert result.features == ["login"]


def test_parse_markdown_fenced_json():
    import json

    raw = f"```json\n{json.dumps(VALID)}\n```"
    result = parse_changelog_output(raw)
    assert result.overall_summary.startswith("Login")


def test_parse_rejects_empty_response():
    with pytest.raises(ChangelogParseError):
        parse_changelog_output("   ")


def test_parse_rejects_invalid_json():
    with pytest.raises(ChangelogParseError):
        parse_changelog_output("not json")


def test_parse_rejects_missing_required_fields():
    with pytest.raises(ChangelogParseError):
        parse_changelog_output('{"features": []}')
