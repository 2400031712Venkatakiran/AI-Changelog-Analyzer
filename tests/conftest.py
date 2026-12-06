"""Shared pytest fixtures. External GitHub and Gemini APIs are always mocked."""

from __future__ import annotations

import pytest
from fastapi.testclient import TestClient

from app.api.dependencies import get_changelog_service
from app.config import get_settings
from app.main import create_app
from app.models.changelog import ChangelogResult
from app.services.changelog_service import ChangelogService


@pytest.fixture
def settings(monkeypatch: pytest.MonkeyPatch):
    monkeypatch.setenv("GEMINI_API_KEY", "test-gemini-key")
    monkeypatch.setenv("GITHUB_TOKEN", "test-github-token")
    monkeypatch.setenv("LLM_MODEL", "gemini-2.5-flash")
    get_settings.cache_clear()
    yield get_settings()
    get_settings.cache_clear()


@pytest.fixture
def sample_changelog() -> ChangelogResult:
    return ChangelogResult(
        summary="Login work landed this week.",
        overall_summary="Authentication files were updated and a bug in session handling was fixed.",
        features=["Added login form"],
        bug_fixes=["Fixed session expiry"],
        improvements=["Refactored auth helpers"],
        breaking_changes=[],
    )


@pytest.fixture
def client(settings, sample_changelog: ChangelogResult):
    class FakeChangelogService(ChangelogService):
        def generate(self, owner: str, repo: str, limit: int | None = None) -> ChangelogResult:
            assert owner
            assert repo
            return sample_changelog

    app = create_app()
    app.dependency_overrides[get_changelog_service] = lambda: FakeChangelogService()
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    get_changelog_service.cache_clear()


SAMPLE_COMMIT_LIST = [
    {
        "sha": "abc123",
        "commit": {
            "message": "Add login form",
            "author": {"name": "Ada Lovelace", "date": "2024-01-01T00:00:00Z"},
        },
    }
]

SAMPLE_COMMIT_DETAIL = {
    "sha": "abc123",
    "files": [
        {
            "filename": "auth.py",
            "status": "modified",
            "additions": 10,
            "deletions": 2,
            "patch": "@@ -1,2 +1,3 @@\n+def login():\n+    return True",
        }
    ],
}
