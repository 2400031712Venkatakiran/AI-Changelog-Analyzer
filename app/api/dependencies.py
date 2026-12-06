"""FastAPI dependencies."""

from functools import lru_cache

from app.services.changelog_service import ChangelogService


@lru_cache
def get_changelog_service() -> ChangelogService:
    return ChangelogService()
