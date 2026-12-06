"""GitHub service tests using mocked HTTP responses."""

from unittest.mock import MagicMock

import pytest
import requests

from app.core.exceptions import (
    GitHubAPIError,
    GitHubAuthenticationError,
    GitHubRateLimitError,
    RepositoryNotFoundError,
)
from app.integrations.github.github_service import GitHubService
from tests.conftest import SAMPLE_COMMIT_DETAIL, SAMPLE_COMMIT_LIST


def _response(status_code: int, payload, links=None, text=""):
    response = MagicMock()
    response.status_code = status_code
    response.json.return_value = payload
    response.links = links or {}
    response.text = text or str(payload)
    if status_code >= 400:
        response.raise_for_status.side_effect = requests.exceptions.HTTPError(
            f"{status_code} error"
        )
    else:
        response.raise_for_status.return_value = None
    return response


def test_list_commits_returns_limited_page(settings):
    session = MagicMock()
    session.request.return_value = _response(200, SAMPLE_COMMIT_LIST)
    service = GitHubService(settings=settings, session=session)

    commits = service.list_commits("octocat", "hello-world", limit=10)

    assert commits[0]["sha"] == "abc123"
    session.request.assert_called_once()
    kwargs = session.request.call_args.kwargs
    assert kwargs["params"]["per_page"] == 10
    assert "Authorization" in kwargs["headers"]


def test_list_commits_follows_pagination(settings):
    session = MagicMock()
    first = _response(
        200,
        [{"sha": "1", "commit": SAMPLE_COMMIT_LIST[0]["commit"]}],
        links={"next": {"url": "https://api.github.com/repos/o/r/commits?page=2"}},
    )
    second = _response(
        200,
        [{"sha": "2", "commit": SAMPLE_COMMIT_LIST[0]["commit"]}],
    )
    session.request.side_effect = [first, second]
    service = GitHubService(settings=settings, session=session)

    commits = service.list_commits("o", "r", limit=2)

    assert [c["sha"] for c in commits] == ["1", "2"]
    assert session.request.call_count == 2


def test_list_commits_maps_404(settings):
    session = MagicMock()
    session.request.return_value = _response(404, {"message": "Not Found"}, text="Not Found")
    service = GitHubService(settings=settings, session=session)

    with pytest.raises(RepositoryNotFoundError):
        service.list_commits("missing", "repo")


def test_list_commits_maps_401(settings):
    session = MagicMock()
    session.request.return_value = _response(401, {"message": "Bad credentials"}, text="Bad")
    service = GitHubService(settings=settings, session=session)

    with pytest.raises(GitHubAuthenticationError):
        service.list_commits("o", "r")


def test_list_commits_maps_rate_limit(settings):
    session = MagicMock()
    session.request.return_value = _response(
        403,
        {"message": "API rate limit exceeded"},
        text="API rate limit exceeded",
    )
    service = GitHubService(settings=settings, session=session)

    with pytest.raises(GitHubRateLimitError):
        service.list_commits("o", "r")


def test_get_processed_commits_attaches_files(settings):
    session = MagicMock()
    session.request.return_value = _response(200, SAMPLE_COMMIT_DETAIL)
    service = GitHubService(settings=settings, session=session)

    processed = service.get_processed_commits("o", "r", SAMPLE_COMMIT_LIST)

    assert processed[0].message == "Add login form"
    assert processed[0].files[0].filename == "auth.py"
    prompt_dict = processed[0].to_prompt_dict()
    assert prompt_dict["Commit:"] == "Add login form"


def test_request_exception_becomes_github_error(settings):
    session = MagicMock()
    session.request.side_effect = requests.exceptions.Timeout("timed out")
    service = GitHubService(settings=settings, session=session)

    with pytest.raises(GitHubAPIError):
        service.list_commits("o", "r")
