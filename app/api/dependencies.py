"""FastAPI dependencies."""

from functools import lru_cache

from app.agents.graph import get_investigation_graph
from app.services.changelog_service import ChangelogService


@lru_cache
def get_changelog_service() -> ChangelogService:
    return ChangelogService()


__all__ = ["get_changelog_service", "get_investigation_graph"]
