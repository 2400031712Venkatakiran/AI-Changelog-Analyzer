"""GitHub REST API client used to retrieve commits and changed files."""

from __future__ import annotations

import logging
from typing import Any

import requests

from app.config import Settings, get_settings
from app.core.exceptions import (
    GitHubAPIError,
    GitHubAuthenticationError,
    GitHubRateLimitError,
    RepositoryNotFoundError,
)
from app.models.changelog import ChangedFile, ProcessedCommit

logger = logging.getLogger(__name__)

GITHUB_API_BASE = "https://api.github.com"


class GitHubService:
    """Read-only GitHub client for commit history and file diffs."""

    def __init__(
        self,
        settings: Settings | None = None,
        session: requests.Session | None = None,
    ) -> None:
        self._settings = settings or get_settings()
        self._session = session or requests.Session()

    def _headers(self) -> dict[str, str]:
        headers = {
            "Accept": "application/vnd.github+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        token = self._settings.github_token
        if token:
            headers["Authorization"] = f"Bearer {token}"
        return headers

    def _request(self, method: str, url: str, **kwargs: Any) -> requests.Response:
        timeout = kwargs.pop("timeout", self._settings.github_timeout_seconds)
        try:
            logger.info("GitHub request %s %s", method, url)
            response = self._session.request(
                method,
                url,
                headers=self._headers(),
                timeout=timeout,
                **kwargs,
            )
        except requests.exceptions.RequestException as exc:
            raise GitHubAPIError(f"GitHub request failed: {exc}") from exc

        if response.status_code == 404:
            raise RepositoryNotFoundError(
                "GitHub repository or commit was not found",
                status_code=404,
            )
        if response.status_code in {401, 403} and "rate limit" in response.text.lower():
            raise GitHubRateLimitError(
                "GitHub API rate limit exceeded",
                status_code=response.status_code,
            )
        if response.status_code in {401, 403}:
            raise GitHubAuthenticationError(
                "GitHub authentication failed",
                status_code=response.status_code,
            )
        try:
            response.raise_for_status()
        except requests.exceptions.HTTPError as exc:
            raise GitHubAPIError(
                f"GitHub HTTP error: {exc}",
                status_code=response.status_code,
            ) from exc
        return response

    def list_commits(
        self,
        owner: str,
        repo: str,
        limit: int | None = None,
    ) -> list[dict[str, Any]]:
        """Return up to `limit` commits, following GitHub pagination when needed."""

        remaining = limit if limit is not None else self._settings.github_commit_limit
        if remaining <= 0:
            return []

        url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/commits"
        params: dict[str, Any] | None = {"per_page": min(remaining, 100)}
        collected: list[dict[str, Any]] = []

        while remaining > 0:
            response = self._request("GET", url, params=params)
            try:
                page = response.json()
            except requests.exceptions.JSONDecodeError as exc:
                raise GitHubAPIError("GitHub returned invalid JSON") from exc
            if not isinstance(page, list) or not page:
                break
            collected.extend(page)
            remaining = (limit if limit is not None else self._settings.github_commit_limit) - len(
                collected
            )
            next_url = response.links.get("next", {}).get("url")
            if not next_url or remaining <= 0:
                break
            url = next_url
            params = None

        requested = limit if limit is not None else self._settings.github_commit_limit
        return collected[:requested]

    def get_commit_details(self, owner: str, repo: str, sha: str) -> dict[str, Any]:
        url = f"{GITHUB_API_BASE}/repos/{owner}/{repo}/commits/{sha}"
        response = self._request("GET", url)
        try:
            data = response.json()
        except requests.exceptions.JSONDecodeError as exc:
            raise GitHubAPIError("GitHub commit detail JSON was invalid") from exc
        if not isinstance(data, dict):
            raise GitHubAPIError("GitHub commit detail payload was not an object")
        return data

    def extract_changed_files(self, commit_detail: dict[str, Any]) -> list[ChangedFile]:
        files = commit_detail.get("files") or []
        changed: list[ChangedFile] = []
        for file in files:
            changed.append(
                ChangedFile(
                    filename=file["filename"],
                    status=file["status"],
                    additions=file["additions"],
                    deletions=file["deletions"],
                    patch=file.get("patch"),
                )
            )
        return changed

    def to_processed_commits(self, commit_list: list[dict[str, Any]]) -> list[ProcessedCommit]:
        processed: list[ProcessedCommit] = []
        for commit in commit_list:
            processed.append(
                ProcessedCommit(
                    sha=commit["sha"],
                    message=commit["commit"]["message"],
                    author=commit["commit"]["author"]["name"],
                    date=commit["commit"]["author"]["date"],
                )
            )
        return processed

    def get_processed_commits(
        self,
        owner: str,
        repo: str,
        commit_list: list[dict[str, Any]],
    ) -> list[ProcessedCommit]:
        """Attach changed-file details to each commit, matching the original flow."""

        processed = self.to_processed_commits(commit_list)
        for commit in processed:
            details = self.get_commit_details(owner, repo, commit.sha)
            commit.files = self.extract_changed_files(details)
        return processed


def get_headers() -> str | None:
    """Compatibility helper: original function returned the token, not headers."""

    return get_settings().github_token


def get_requests(owner: str, repo: str, limit: int = 10) -> list[dict[str, Any]]:
    """Compatibility wrapper around GitHubService.list_commits."""

    return GitHubService().list_commits(owner, repo, limit=limit)


def convert_data_into_response(datas: list[dict[str, Any]]) -> list[dict[str, Any]]:
    return [commit.to_prompt_dict() for commit in GitHubService().to_processed_commits(datas)]


def get_commit_details(commit_owner: str, commit_repo: str, commit_sha: str) -> dict[str, Any]:
    return GitHubService().get_commit_details(commit_owner, commit_repo, commit_sha)


def get_file_data(commit_data: dict[str, Any]) -> list[dict[str, Any]]:
    return [file.model_dump() for file in GitHubService().extract_changed_files(commit_data)]


def get_processed_commit(
    owner: str,
    repo: str,
    datas: list[dict[str, Any]],
) -> list[dict[str, Any]]:
    commits = GitHubService().get_processed_commits(owner, repo, datas)
    return [commit.to_prompt_dict() for commit in commits]
