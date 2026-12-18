"""Changelog HTTP routes. Path and query params match the original API."""

from fastapi import APIRouter, Depends, Query

from app.api.dependencies import get_changelog_service
from app.models.changelog import ChangelogResult
from app.services.changelog_service import ChangelogService
from app.core.guardrails import validate_commit_limit, validate_repository_name

router = APIRouter()


@router.post("/ai_changelog_analyzer", response_model=ChangelogResult)
def generate_changelog(
    owner: str = Query(..., min_length=1, description="GitHub repository owner"),
    repo: str = Query(..., min_length=1, description="GitHub repository name"),
    limit: int | None = Query(
        default=None,
        ge=1,
        le=100,
        description="Optional commit limit; defaults to GITHUB_COMMIT_LIMIT",
    ),
    service: ChangelogService = Depends(get_changelog_service),
) -> ChangelogResult:
    validate_repository_name(owner, repo)
    if limit is not None:
        validate_commit_limit(limit)
    return service.generate(owner=owner, repo=repo, limit=limit)
