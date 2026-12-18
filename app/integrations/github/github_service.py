"""GitHub REST API client used to retrieve commits and changed files."""

from __future__ import annotations

import logging
import random
import time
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
from app.core.observability import timed_metric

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
        attempts = self._settings.github_retry_attempts
        last_request_error: requests.exceptions.RequestException | None = None
        for attempt in range(attempts):
            try:
                logger.info("GitHub request %s %s", method, url)
                with timed_metric("github_api_latency_ms"):
                    response = self._session.request(
                        method,
                        url,
                        headers=self._headers(),
                        timeout=timeout,
                        **kwargs,
                    )
            except requests.exceptions.Timeout as exc:
                last_request_error = exc
                if attempt + 1 < attempts:
                    time.sleep(self._settings.retry_backoff_seconds * (2 ** attempt) * (1 + random.random()))
                    continue
                raise GitHubAPIError(f"GitHub request timed out: {exc}") from exc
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
            if response.status_code in {429, 502, 503, 504} and attempt + 1 < attempts:
                time.sleep(self._settings.retry_backoff_seconds * (2 ** attempt) * (1 + random.random()))
                continue
            try:
                response.raise_for_status()
            except requests.exceptions.HTTPError as exc:
                raise GitHubAPIError(
                    f"GitHub HTTP error: {exc}",
                    status_code=response.status_code,
                ) from exc
            return response
        if last_request_error is not None:
            raise GitHubAPIError(f"GitHub request timed out: {last_request_error}") from last_request_error
        raise GitHubAPIError("GitHub request failed after bounded retries")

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
            try:
                filename = str(file.get("filename", "")).strip()
                if not filename:
                    continue
                changed.append(
                    ChangedFile(
                        filename=filename,
                        status=str(file.get("status") or "modified"),
                        additions=int(file.get("additions") or 0),
                        deletions=int(file.get("deletions") or 0),
                        patch=file.get("patch"),
                    )
                )
            except (TypeError, ValueError):
                continue
        return changed

    def to_processed_commits(self, commit_list: list[dict[str, Any]]) -> list[ProcessedCommit]:
        processed: list[ProcessedCommit] = []
        for commit in commit_list:
            try:
                sha = str(commit.get("sha") or "").strip()
                commit_data = commit.get("commit") or {}
                author_data = commit_data.get("author") or {}
                if not sha:
                    continue
                processed.append(
                    ProcessedCommit(
                        sha=sha,
                        message=str(commit_data.get("message") or ""),
                        author=str(author_data.get("name") or "Unknown"),
                        date=str(author_data.get("date") or ""),
                    )
                )
            except (AttributeError, TypeError):
                continue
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
