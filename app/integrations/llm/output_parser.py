"""Parse and validate Gemini changelog JSON."""

from __future__ import annotations

import json
import re
from json import JSONDecodeError

from pydantic import ValidationError

from app.core.exceptions import ChangelogParseError
from app.models.changelog import ChangelogResult

_FENCE_RE = re.compile(r"```(?:json)?\s*(.*?)\s*```", re.DOTALL | re.IGNORECASE)


def extract_json_text(raw: str | None) -> str:
    """Return JSON text, stripping optional markdown fences."""

    if raw is None or not raw.strip():
        raise ChangelogParseError("Gemini returned an empty response")
    text = raw.strip()
    fenced = _FENCE_RE.search(text)
    if fenced:
        return fenced.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start : end + 1]
    return text


def parse_changelog_output(raw: str | None) -> ChangelogResult:
    """Load JSON and validate it against ChangelogResult."""

    payload = extract_json_text(raw)
    try:
        data = json.loads(payload)
    except JSONDecodeError as exc:
        raise ChangelogParseError("Gemini response was not valid JSON") from exc
    if not isinstance(data, dict):
        raise ChangelogParseError("Gemini JSON must be an object")
    try:
        return ChangelogResult.model_validate(data)
    except ValidationError as exc:
        raise ChangelogParseError("Gemini JSON did not match the changelog schema") from exc
