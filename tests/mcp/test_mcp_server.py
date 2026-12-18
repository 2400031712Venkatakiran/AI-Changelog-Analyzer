"""Tests for MCP registration and its existing-service adapters."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import MagicMock

import pytest

from app.core.exceptions import (
    GitHubAPIError,
    GitHubRateLimitError,
    LLMError,
    RepositoryNotFoundError,
)
from app.mcp.server import create_mcp_server
from app.models.changelog import ChangedFile, ChangelogResult


def _names(items) -> set[str]:
    return {item.name for item in items}


def _tool_payload(result) -> object:
    if isinstance(result, tuple) and len(result) == 2:
        structured = result[1]
        if isinstance(structured, dict) and "result" in structured:
            return structured["result"]
    if isinstance(result, list) and result:
        text = getattr(result[0], "text", None)
        if text is not None:
            return json.loads(text)
    return result


def test_server_registers_tools_resources_and_prompts():
    github = MagicMock()
    changelog = MagicMock()
    server = create_mcp_server(github_service=github, changelog_service=changelog)

    tools = asyncio.run(server.list_tools())
    resources = asyncio.run(server.list_resources())
    prompts = asyncio.run(server.list_prompts())

    assert _names(tools) == {
        "get_repository_commits",
        "get_commit_details",
        "generate_changelog",
        "generate_context_aware_changelog",
    }
    assert {str(resource.uri) for resource in resources} == {
        "changelog://about",
        "changelog://workflow",
        "changelog://output-schema",
    }
    assert _names(prompts) == {
        "analyze_repository_changes",
        "summarize_commit",
        "review_potential_breaking_changes",
    }


def test_get_repository_commits_reuses_github_service():
    github = MagicMock()
    github.list_commits.return_value = [{"sha": "abc1234"}]
    server = create_mcp_server(github_service=github, changelog_service=MagicMock())

    result = asyncio.run(
        server.call_tool(
            "get_repository_commits",
            {"owner": "octocat", "repo": "hello-world", "limit": 5},
        )
    )
    result = _tool_payload(result)

    assert result == [{"sha": "abc1234"}]
    github.list_commits.assert_called_once_with("octocat", "hello-world", limit=5)


def test_get_commit_details_reuses_github_service():
    github = MagicMock()
    github.get_commit_details.return_value = {
        "sha": "abc1234",
        "files": [
            {
                "filename": "app.py",
                "status": "modified",
                "additions": 2,
                "deletions": 1,
                "patch": "@@",
            }
        ],
    }
    github.extract_changed_files.return_value = [
        ChangedFile(
            filename="app.py",
            status="modified",
            additions=2,
            deletions=1,
            patch="@@",
        )
    ]
    server = create_mcp_server(github_service=github, changelog_service=MagicMock())

    result = asyncio.run(
        server.call_tool(
            "get_commit_details",
            {"owner": "octocat", "repo": "hello-world", "commit_sha": "abc1234"},
        )
    )
    result = _tool_payload(result)

    assert result["changed_files"][0]["filename"] == "app.py"
    github.get_commit_details.assert_called_once_with(
        "octocat",
        "hello-world",
        "abc1234",
    )


def test_generate_changelog_reuses_changelog_service(sample_changelog):
    github = MagicMock()
    changelog = MagicMock()
    changelog.generate.return_value = sample_changelog
    server = create_mcp_server(github_service=github, changelog_service=changelog)

    result = asyncio.run(
        server.call_tool(
            "generate_changelog",
            {"owner": "octocat", "repo": "hello-world", "limit": 3},
        )
    )
    result = _tool_payload(result)

    assert result["summary"] == sample_changelog.summary
    changelog.generate.assert_called_once_with("octocat", "hello-world", limit=3)


def test_generate_context_aware_changelog_reuses_shared_service(sample_changelog):
    changelog = MagicMock()
    changelog.generate_context_aware.return_value = (
        sample_changelog,
        {"estimated_token_count": 42, "files_selected": 2},
    )
    server = create_mcp_server(github_service=MagicMock(), changelog_service=changelog)

    result = asyncio.run(
        server.call_tool(
            "generate_context_aware_changelog",
            {"owner": "octocat", "repo": "hello-world", "limit": 3},
        )
    )
    result = _tool_payload(result)

    assert result["changelog"]["summary"] == sample_changelog.summary
    assert result["context_metadata"]["estimated_token_count"] == 42
    changelog.generate_context_aware.assert_called_once_with(
        "octocat",
        "hello-world",
        limit=3,
    )


@pytest.mark.parametrize(
    ("arguments", "message"),
    [
        (
            {"owner": "bad owner", "repo": "repo", "limit": 5},
            "valid GitHub",
        ),
        (
            {"owner": "owner", "repo": "repo", "limit": 101},
            "validation",
        ),
    ],
)
def test_invalid_repository_or_limit_returns_mcp_error(arguments, message):
    server = create_mcp_server(github_service=MagicMock(), changelog_service=MagicMock())

    with pytest.raises(Exception) as exc_info:
        asyncio.run(server.call_tool("get_repository_commits", arguments))

    assert message.lower() in str(exc_info.value).lower()


def test_missing_repository_is_mapped_to_tool_error():
    github = MagicMock()
    github.list_commits.side_effect = RepositoryNotFoundError("repository not found")
    server = create_mcp_server(github_service=github, changelog_service=MagicMock())

    with pytest.raises(Exception) as exc_info:
        asyncio.run(
            server.call_tool(
                "get_repository_commits",
                {"owner": "missing", "repo": "repo", "limit": 10},
            )
        )

    assert "not found" in str(exc_info.value).lower()


@pytest.mark.parametrize(
    "exception",
    [
        GitHubRateLimitError("rate limit"),
        GitHubAPIError("github failure"),
        LLMError("gemini failure"),
    ],
)
def test_external_errors_are_mapped_to_mcp_errors(exception):
    github = MagicMock()
    changelog = MagicMock()
    if isinstance(exception, LLMError):
        changelog.generate.side_effect = exception
        tool_name = "generate_changelog"
        arguments = {"owner": "owner", "repo": "repo", "limit": 10}
    else:
        github.list_commits.side_effect = exception
        tool_name = "get_repository_commits"
        arguments = {"owner": "owner", "repo": "repo", "limit": 10}
    server = create_mcp_server(github_service=github, changelog_service=changelog)

    with pytest.raises(Exception):
        asyncio.run(server.call_tool(tool_name, arguments))


def test_output_schema_resource_uses_changelog_result():
    server = create_mcp_server(github_service=MagicMock(), changelog_service=MagicMock())
    contents = asyncio.run(server.read_resource("changelog://output-schema"))

    payload = contents[0].content
    assert "ChangelogResult" in str(payload)
    assert "summary" in str(payload)


def test_prompts_include_required_arguments():
    server = create_mcp_server(github_service=MagicMock(), changelog_service=MagicMock())

    repository_prompt = asyncio.run(
        server.get_prompt(
            "analyze_repository_changes",
            {"owner": "octocat", "repo": "hello-world", "limit": 5},
        )
    )
    commit_prompt = asyncio.run(
        server.get_prompt(
            "summarize_commit",
            {"owner": "octocat", "repo": "hello-world", "commit_sha": "abc1234"},
        )
    )

    assert "octocat/hello-world" in str(repository_prompt)
    assert "abc1234" in str(commit_prompt)
