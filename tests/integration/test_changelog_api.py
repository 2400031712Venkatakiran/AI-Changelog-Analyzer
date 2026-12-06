"""HTTP tests for the original changelog endpoint."""

from fastapi.testclient import TestClient

from app.api.dependencies import get_changelog_service
from app.core.exceptions import GitHubAPIError, RepositoryNotFoundError
from app.main import create_app
from app.services.changelog_service import ChangelogService


def test_ai_changelog_analyzer_success(client):
    response = client.post("/ai_changelog_analyzer?owner=octocat&repo=hello-world")
    assert response.status_code == 200
    body = response.json()
    assert body["summary"]
    assert "features" in body
    assert "bug_fixes" in body
    assert "breaking_changes" in body


def test_missing_query_params_return_422(client):
    response = client.post("/ai_changelog_analyzer")
    assert response.status_code == 422


def test_github_failure_returns_502(settings, sample_changelog):
    class FailingService(ChangelogService):
        def generate(self, owner: str, repo: str, limit: int | None = None):
            raise GitHubAPIError("boom", status_code=500)

    app = create_app()
    app.dependency_overrides[get_changelog_service] = lambda: FailingService()
    with TestClient(app) as test_client:
        response = test_client.post("/ai_changelog_analyzer?owner=octocat&repo=hello-world")
    assert response.status_code == 502
    assert response.json()["detail"] == "Failed to retrieve GitHub data"


def test_missing_repository_returns_404(settings):
    class MissingRepoService(ChangelogService):
        def generate(self, owner: str, repo: str, limit: int | None = None):
            raise RepositoryNotFoundError("missing", status_code=404)

    app = create_app()
    app.dependency_overrides[get_changelog_service] = lambda: MissingRepoService()
    with TestClient(app) as test_client:
        response = test_client.post("/ai_changelog_analyzer?owner=nope&repo=missing")
    assert response.status_code == 404
