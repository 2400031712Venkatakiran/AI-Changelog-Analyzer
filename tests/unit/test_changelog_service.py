"""Changelog orchestration uses GitHub output as the LLM prompt source."""

from unittest.mock import MagicMock

from app.models.changelog import ChangelogResult, ProcessedCommit
from app.services.changelog_service import ChangelogService


def test_generate_calls_github_then_llm(settings):
    github = MagicMock()
    github.list_commits.return_value = [{"sha": "abc123"}]
    github.get_processed_commits.return_value = [
        ProcessedCommit(
            sha="abc123",
            message="Add login form",
            author="Ada",
            date="2024-01-01T00:00:00Z",
            files=[],
        )
    ]
    llm = MagicMock()
    llm.analyze_changelog.return_value = ChangelogResult(
        summary="s",
        overall_summary="o",
        features=["login"],
        bug_fixes=[],
        improvements=[],
        breaking_changes=[],
    )
    service = ChangelogService(github_service=github, llm_service=llm)

    result = service.generate("octocat", "hello-world", limit=5)

    github.list_commits.assert_called_once_with("octocat", "hello-world", limit=5)
    github.get_processed_commits.assert_called_once()
    prompt = llm.analyze_changelog.call_args.args[0]
    assert "Add login form" in prompt
    assert result.features == ["login"]
