"""Parse and validate Gemini changelog JSON."""

from __future__ import annotations

import json
import re
from json import JSONDecodeError

from pydantic import ValidationError

from app.core.exceptions import ChangelogParseError
from app.models.changelog import ChangelogResult
from app.core.guardrails import redact_secrets


def validate_breaking_change_evidence(
    result: ChangelogResult,
    evidence_text: str,
) -> ChangelogResult:
    """Down-grade unsupported breaking-change claims to uncertainty."""

    if not result.breaking_changes:
        return result
    evidence = evidence_text.lower()
    validated: list[str] = []
    for claim in result.breaking_changes:
        claim_words = [
            word
            for word in re.findall(r"[A-Za-z][A-Za-z0-9_.-]{2,}", claim.lower())
            if word not in evidence
        ]
        if evidence.strip() and (not claim_words or any(word in evidence for word in claim_words)):
            validated.append(claim)
        else:
            validated.append(f"Insufficient evidence: {claim}")
    return result.model_copy(update={"breaking_changes": validated})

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


def parse_changelog_output(
    raw: str | None,
    evidence_text: str | None = None,
) -> ChangelogResult:
    """Load JSON and validate it against ChangelogResult."""

    payload = extract_json_text(raw)
    try:
        data = json.loads(payload)
    except JSONDecodeError as exc:
        raise ChangelogParseError("Gemini response was not valid JSON") from exc
    if not isinstance(data, dict):
        raise ChangelogParseError("Gemini JSON must be an object")
    try:
        result = ChangelogResult.model_validate(data)
    except ValidationError as exc:
        raise ChangelogParseError("Gemini JSON did not match the changelog schema") from exc
    result = result.model_copy(update={
        "summary": redact_secrets(result.summary),
        "overall_summary": redact_secrets(result.overall_summary),
        "features": [redact_secrets(item) for item in result.features],
        "bug_fixes": [redact_secrets(item) for item in result.bug_fixes],
        "improvements": [redact_secrets(item) for item in result.improvements],
        "breaking_changes": [redact_secrets(item) for item in result.breaking_changes],
    })
    if evidence_text is not None:
        return validate_breaking_change_evidence(result, evidence_text)
    return result
