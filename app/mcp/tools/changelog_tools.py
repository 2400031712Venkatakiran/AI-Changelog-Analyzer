"""MCP tools backed by the existing GitHub and changelog services."""

from __future__ import annotations

import re
from typing import Annotated

from mcp.server.fastmcp import FastMCP
from mcp.server.fastmcp.exceptions import ToolError
from pydantic import Field

from app.core.exceptions import (
    ChangelogAnalyzerError,
    ChangelogParseError,
    GitHubAPIError,
    GitHubAuthenticationError,
    GitHubRateLimitError,
    LLMConfigurationError,
    LLMError,
    RepositoryNotFoundError,
)
from app.integrations.github.github_service import GitHubService
from app.services.changelog_service import ChangelogService

_GITHUB_NAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9.-]*[A-Za-z0-9])?$")
_SHA_RE = re.compile(r"^[0-9A-Fa-f]{7,64}$")


def _validate_repository(owner: str, repo: str) -> None:
    if len(owner) > 39 or not _GITHUB_NAME_RE.fullmatch(owner):
        raise ToolError("owner must be a valid GitHub user or organization name")
    if len(repo) > 100 or not _GITHUB_NAME_RE.fullmatch(repo):
        raise ToolError("repo must be a valid GitHub repository name")


def _tool_error_message(exc: ChangelogAnalyzerError) -> str:
    if isinstance(exc, RepositoryNotFoundError):
        return str(exc) or "GitHub repository or commit was not found"
    if isinstance(exc, GitHubAuthenticationError):
        return "GitHub authentication failed"
    if isinstance(exc, GitHubRateLimitError):
        return "GitHub API rate limit exceeded"
    if isinstance(exc, GitHubAPIError):
        return "Failed to retrieve GitHub data"
    if isinstance(exc, LLMConfigurationError):
        return str(exc)
    if isinstance(exc, ChangelogParseError):
        return str(exc)
    if isinstance(exc, LLMError):
        return "Failed to generate the changelog with the language model"
    return "Changelog Analyzer operation failed"


def register_changelog_tools(
    server: FastMCP,
    github_service: GitHubService,
    changelog_service: ChangelogService,
) -> None:
    """Register tools that delegate to existing application services."""

    @server.tool(
        name="get_repository_commits",
        description="Retrieve recent commits from a GitHub repository.",
    )
    def get_repository_commits(
        owner: Annotated[
            str,
            Field(min_length=1, max_length=39, description="GitHub owner"),
        ],
        repo: Annotated[
            str,
            Field(min_length=1, max_length=100, description="GitHub repository"),
        ],
        limit: Annotated[
            int,
            Field(ge=1, le=100, description="Maximum commits to retrieve"),
        ] = 10,
    ) -> list[dict]:
        _validate_repository(owner, repo)
        try:
            return github_service.list_commits(owner, repo, limit=limit)
        except ChangelogAnalyzerError as exc:
            raise ToolError(_tool_error_message(exc)) from exc

    @server.tool(
        name="get_commit_details",
        description="Retrieve commit metadata and changed files for a GitHub commit.",
    )
    def get_commit_details(
        owner: Annotated[
            str,
            Field(min_length=1, max_length=39, description="GitHub owner"),
        ],
        repo: Annotated[
            str,
            Field(min_length=1, max_length=100, description="GitHub repository"),
        ],
        commit_sha: Annotated[
            str,
            Field(min_length=7, max_length=64, description="Full or abbreviated commit SHA"),
        ],
    ) -> dict:
        _validate_repository(owner, repo)
        if not _SHA_RE.fullmatch(commit_sha):
            raise ToolError("commit_sha must contain 7 to 64 hexadecimal characters")
        try:
            details = github_service.get_commit_details(owner, repo, commit_sha)
            return {
                **details,
                "changed_files": [
                    file.model_dump()
                    for file in github_service.extract_changed_files(details)
                ],
            }
        except ChangelogAnalyzerError as exc:
            raise ToolError(_tool_error_message(exc)) from exc

    @server.tool(
        name="generate_changelog",
        description="Retrieve repository commits and generate a validated structured changelog.",
    )
    def generate_changelog(
        owner: Annotated[
            str,
            Field(min_length=1, max_length=39, description="GitHub owner"),
        ],
        repo: Annotated[
            str,
            Field(min_length=1, max_length=100, description="GitHub repository"),
        ],
        limit: Annotated[
            int,
            Field(ge=1, le=100, description="Maximum commits to analyze"),
        ] = 10,
    ) -> dict:
        _validate_repository(owner, repo)
        try:
            result = changelog_service.generate(owner, repo, limit=limit)
            return result.model_dump()
        except ChangelogAnalyzerError as exc:
            raise ToolError(_tool_error_message(exc)) from exc

    @server.tool(
        name="generate_context_aware_changelog",
        description=(
            "Retrieve and filter repository changes, then generate a changelog "
            "from assembled bounded context."
        ),
    )
    def generate_context_aware_changelog(
        owner: Annotated[
            str,
            Field(min_length=1, max_length=39, description="GitHub owner"),
        ],
        repo: Annotated[
            str,
            Field(min_length=1, max_length=100, description="GitHub repository"),
        ],
        limit: Annotated[
            int,
            Field(ge=1, le=100, description="Maximum commits to analyze"),
        ] = 10,
    ) -> dict:
        _validate_repository(owner, repo)
        try:
            result, context_metadata = changelog_service.generate_context_aware(
                owner,
                repo,
                limit=limit,
            )
            return {
                "changelog": result.model_dump(),
                "context_metadata": context_metadata,
            }
        except ChangelogAnalyzerError as exc:
            raise ToolError(_tool_error_message(exc)) from exc
